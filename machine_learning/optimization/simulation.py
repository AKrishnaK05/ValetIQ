"""Reproducible, finite discrete-event resource experiments."""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from heapq import heappop, heappush
from itertools import count
import json
from pathlib import Path
from time import monotonic

import numpy as np

from machine_learning.optimization.parking_optimizer import (
    SIZE_ORDER, FacilityPool, VehicleRequest, allocate_mip_optimized,
)
from machine_learning.optimization.valet_dispatcher import (
    RetrievalTask, ValetCandidate, assign_bipartite_optimized,
)


@dataclass(frozen=True)
class Scenario:
    arrivals: int = 65
    staff: int = 5
    spaces: int = 30
    closed: bool = False
    travel_multiplier: float = 1.0
    synchronized_retrieval: bool = False
    large_fraction: float = 0.20
    arrival_window: int = 7200


SCENARIOS = {
    "normal":Scenario(),
    "peak":Scenario(arrivals=105),
    "event_surge":Scenario(arrivals=105,arrival_window=2400),
    "reduced_staffing":Scenario(staff=3),
    "facility_closure":Scenario(closed=True),
    "capacity_pressure":Scenario(spaces=16),
    "slow_travel":Scenario(travel_multiplier=1.7),
    "retrieval_surge":Scenario(synchronized_retrieval=True),
    "large_vehicle_mix":Scenario(large_fraction=0.55),
}
POLICIES = ("first_fcfs","nearest_least_loaded","operational_heuristic","mip_bipartite")


def workload(config, seed):
    rng = np.random.default_rng(seed)
    times = sorted(rng.integers(0,config.arrival_window,config.arrivals))
    return [{
        "id":str(i),"arrive":int(t),"size":str(rng.choice(list(SIZE_ORDER),p=[0.2,0.8-config.large_fraction,config.large_fraction])),
        "inspect":int(rng.integers(45,100)),"fetch_extra":int(rng.integers(20,90)),
        "retrieve":config.arrival_window+120 if config.synchronized_retrieval else int(t+rng.integers(800,4100)),
        "handover":int(rng.integers(45,120)),
    } for i,t in enumerate(times)]


def simulate(config, requests, policy):
    start = monotonic()
    serial = count()
    events, queue = [], []
    now = last = occupied_seconds = peak_queue = 0
    slots = {}
    distances = {"near":280,"far":640}
    for facility in distances:
        if facility=="near" and config.closed:
            continue
        for i in range(config.spaces//2):
            slots[f"{facility}-{i:02}"] = (facility, list(SIZE_ORDER)[i%3])
    holds, parked, states = {},set(),{}
    staff = [f"v{i}" for i in range(config.staff*2)]
    free = set(staff[:config.staff])
    locations = dict.fromkeys(staff)
    counts, busy, on_shift_busy = Counter(),Counter(),Counter()
    collection_wait, retrieval, allocated_distances = [],[],[]
    missing = 0
    solver_seconds = 0
    allocation_experiments = Counter()

    def push(when, action, item):
        heappush(events,(when,next(serial),action,item))

    def travel(facility):
        return round(config.travel_multiplier*distances[facility]/3.4)

    def occupy_staff(valet, duration):
        busy[valet] += duration
        scheduled_end = config.arrival_window if valet in staff[:config.staff] else now+duration
        on_shift_busy[valet] += max(0,min(now+duration,scheduled_end)-now)

    for row in requests:
        push(row["arrive"],"arrival",row)
    push(config.arrival_window,"shift",None)
    shift = 0

    def reserve(batch):
        nonlocal missing, solver_seconds
        candidates = {key:val for key,val in slots.items() if key not in holds}
        choices = {}
        if policy=="mip_bipartite":
            pools = [FacilityPool(f,distances[f],0,sum(v[0]==f for v in slots.values()),
                                 sum(slots[s][0]==f for s in holds),
                                 dict(Counter(t for fac,t in candidates.values() if fac==f))) for f in distances]
            tick = monotonic()
            result = allocate_mip_optimized([VehicleRequest(row["id"],row["size"]) for _,row in batch],pools,strict=True)
            solver_seconds += monotonic()-tick
            allocation_experiments[result["method"]] += 1
            choices = {row["session_id"]:(row["facility_id"],row["tier"]) for row in result["assignments"]}
        for valet,row in batch:
            identifier = row["id"]
            options = [(key,fac,tier) for key,(fac,tier) in candidates.items()
                       if SIZE_ORDER[tier]>=SIZE_ORDER[row["size"]]]
            if policy=="mip_bipartite":
                options = [item for item in options if item[1:]==choices.get(identifier)]
            elif policy=="nearest_least_loaded":
                options.sort(key=lambda item:(distances[item[1]],item[0]))
            elif policy=="operational_heuristic":
                def cost(item):
                    facility = item[1]
                    occupied = sum(slots[s][0]==facility for s in holds)
                    capacity = sum(fac==facility for fac,_ in slots.values())
                    score = distances[facility]+500*max(0,occupied/capacity-0.85)
                    return score+35*(item[2]!=row["size"]),item[0]
                options.sort(key=cost)
            if not options:
                missing += 1
                states[identifier] = "unallocated"
                if valet in staff[shift*config.staff:(shift+1)*config.staff]:
                    free.add(valet)
                continue
            key,facility,tier = options[0]
            assert key not in holds and SIZE_ORDER[tier]>=SIZE_ORDER[row["size"]]
            del candidates[key]
            holds[key] = identifier
            allocated_distances.append(distances[facility])
            occupy_staff(valet,travel(facility))
            push(now+travel(facility),"park",(valet,row,key))

    def release(valet,facility=None):
        locations[valet] = facility
        if valet in staff[shift*config.staff:(shift+1)*config.staff]:
            free.add(valet)

    while events:
        now = events[0][0]
        occupied_seconds += len(parked)*(now-last)
        last = now
        inspections = []
        while events and events[0][0]==now:
            _,_,action,item = heappop(events)
            if action=="arrival":
                states[item["id"]]="collection_wait"
                queue.append(("collect",item,None,now))
            elif action=="shift":
                shift = 1
                free = set(staff[config.staff:])
            elif action=="inspection":
                inspections.append(item)
            elif action=="park":
                valet,row,key = item
                parked.add(key)
                states[row["id"]]="parked"
                release(valet,slots[key][0])
                push(max(now,row["retrieve"]),"retrieve",(row,key))
            elif action=="retrieve":
                row,key = item
                queue.append(("retrieve",row,key,now))
            elif action=="ready":
                valet,row,key,requested = item
                retrieval.append(now-requested)
                release(valet)
                push(now+row["handover"],"handover",(row,key))
            elif action=="handover":
                row,key = item
                assert holds.pop(key)==row["id"]
                parked.remove(key)
                states[row["id"]]="completed"
        if inspections:
            reserve(inspections)
        peak_queue = max(peak_queue,len(queue))
        if not free or not queue:
            continue
        recommendations = {}
        if policy=="mip_bipartite":
            waiting = [RetrievalTask(row["id"],slots[key][0],travel(slots[key][0])+row["fetch_extra"])
                       for kind,row,key,_ in queue if kind=="retrieve"]
            candidates = [ValetCandidate(v,locations[v],0) for v in sorted(free)]
            tick = monotonic()
            assignments = assign_bipartite_optimized(waiting,candidates,capacity=1)["assignments"]
            solver_seconds += monotonic()-tick
            recommendations = {item["session_id"]:item["valet_id"] for item in assignments}
        remaining = []
        reserved_staff = set(recommendations.values())
        for kind,row,key,queued in queue:
            if not free:
                remaining.append((kind,row,key,queued))
                continue
            facility = slots[key][0] if key else None
            valet = recommendations.get(row["id"])
            if valet is None:
                unreserved = free-reserved_staff
                if not unreserved or (recommendations and kind=="retrieve"):
                    remaining.append((kind,row,key,queued))
                    continue
                valet = min(unreserved,key=lambda v: (0 if policy=="first_fcfs" or locations[v]==facility else 1, v))
            free.remove(valet)
            counts[valet] += 1
            if kind=="collect":
                collection_wait.append(now-queued)
                occupy_staff(valet,row["inspect"])
                push(now+row["inspect"],"inspection",(valet,row))
            else:
                duration = travel(facility)+row["fetch_extra"]+(25 if locations[valet]==facility else 90)
                occupy_staff(valet,duration)
                push(now+duration,"ready",(valet,row,key,queued))
        queue = remaining
    assert not holds and not parked
    return {
        "arrivals":len(requests),"completed":sum(s=="completed" for s in states.values()),
        "unallocated":missing,"unserved":len(requests)-sum(s=="completed" for s in states.values()),
        "collection_wait_mean_seconds":float(np.mean(collection_wait)) if collection_wait else None,
        "retrieval_mean_seconds":float(np.mean(retrieval)) if retrieval else None,
        "retrieval_median_seconds":float(np.median(retrieval)) if retrieval else None,
        "retrieval_p95_seconds":float(np.percentile(retrieval,95)) if retrieval else None,
        "retrieval_sla":float(np.mean(np.array(retrieval)<=300)) if retrieval else None,
        "maximum_queue":peak_queue,"mean_distance_meters":float(np.mean(allocated_distances)) if allocated_distances else None,
        "parking_utilization":occupied_seconds/(len(slots)*now),
        "staff_busy_seconds":sum(busy.values()),"scheduled_staff_utilization":sum(on_shift_busy.values())/(config.staff*now),
        "task_count_std":float(np.std([counts[v] for v in staff])),
        "constraint_violations":0,"allocation_methods":dict(allocation_experiments),
        "solver_seconds":solver_seconds,"execution_seconds":monotonic()-start,
    }


def experiment(seeds):
    rows = []
    for name,config in SCENARIOS.items():
        for seed in seeds:
            requests = workload(config,seed)
            for policy in POLICIES:
                rows.append({"scenario":name,"seed":seed,"policy":policy,**simulate(config,requests,policy)})
    summary = []
    for name in SCENARIOS:
        for policy in POLICIES:
            group = [r for r in rows if r["scenario"]==name and r["policy"]==policy]
            metrics = {}
            for key in ("completed","unserved","retrieval_p95_seconds","retrieval_sla","parking_utilization"):
                values = [r[key] for r in group if r[key] is not None]
                metrics[key] = {"mean":float(np.mean(values)),"min":min(values),"max":max(values)} if values else None
            summary.append({"scenario":name,"policy":policy,**metrics})
    return {"source":"simulation","seeds":seeds,"scenarios":{k:asdict(v) for k,v in SCENARIOS.items()},
            "runs":rows,"summary":summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--seeds",type=int,nargs="+",default=[42,73,101,201,303])
    args = parser.parse_args()
    began = monotonic()
    result = experiment(args.seeds)
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps({"runs":len(result["runs"]),"seconds":monotonic()-began,"output":str(args.output)}))


if __name__=="__main__":
    main()
