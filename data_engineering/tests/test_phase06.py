from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import numpy as np
import pytest

from machine_learning.evaluation.phase06 import score
from machine_learning.evaluation.artifact import load_native
from machine_learning.optimization import parking_optimizer as parking
from machine_learning.optimization.simulation import Scenario, simulate, workload
from machine_learning.optimization.valet_dispatcher import RetrievalTask, ValetCandidate, assign_bipartite_optimized
from machine_learning.point_in_time import demand_features, demand_label, parked_label, temporal_partition

ORIGIN = datetime(2025,1,1,12,tzinfo=timezone.utc)


def date(minutes):
    return ORIGIN+timedelta(minutes=minutes)


def test_label_windows_and_knowledge():
    events = [(date(-30),date(2)),(date(-10),date(-10)),(date(0),date(0)),
              (date(30),date(31)),(date(31),date(31)),(date(60),date(60))]
    assert demand_features(ORIGIN,events)["recent_hour"] == 2
    assert demand_label(ORIGIN,30,events,date(121),date(121)) == 1
    assert demand_label(ORIGIN,60,events,date(121),date(121)) == 3
    assert demand_label(ORIGIN,120,events,date(120),date(120)) is None
    assert temporal_partition(date(0),date(30),date(30),date(60),date(121)) is None
    assert temporal_partition(date(30),date(59),date(30),date(60),date(121)) == "validation"
    assert parked_label(date(0),date(0),15,date(60)) is None
    assert parked_label(date(0),None,15,date(10)) is None
    assert parked_label(date(0),None,15,date(60)) == 0
    assert score([0,0],[1,0])["wape"] is None


def test_shared_features_utc_offsets():
    events = [(date(-60),date(-60)),(date(-1),date(-1))]
    shifted = ORIGIN.astimezone(timezone(timedelta(hours=5,minutes=30)))
    assert demand_features(shifted,events)==demand_features(ORIGIN,events)
    assert demand_features(ORIGIN,events)["recent_hour"]==1


def test_optimizer_capacity_and_timeout(monkeypatch):
    requests = [parking.VehicleRequest("one","LARGE"),parking.VehicleRequest("two","LARGE")]
    pools = [parking.FacilityPool("full",10,0,1,1,{"LARGE":20}),
             parking.FacilityPool("room",20,0,1,0,{"LARGE":20})]
    assert parking.allocate_mip_optimized(requests,pools,strict=True)["assigned_count"]==1
    monkeypatch.setattr(parking,"milp",lambda **kwargs:SimpleNamespace(success=False))
    fallback = parking.allocate_mip_optimized(requests,pools,strict=True)
    assert fallback["fallback_reason"]=="solver_timeout_or_infeasible"
    assert fallback["assigned_count"]==1
    assert not assign_bipartite_optimized([RetrievalTask("one","full",30)],
                                          [ValetCandidate("v",None,3)],capacity=3)["assignments"]


def test_discrete_event_repeatability():
    scenario = Scenario(arrivals=26,staff=3,spaces=16)
    first = workload(scenario,17)
    assert first==workload(scenario,17)
    for policy in ("nearest_least_loaded","mip_bipartite"):
        a,b = (simulate(scenario,first,policy) for _ in range(2))
        timing = {"execution_seconds","solver_seconds"}
        assert {k:v for k,v in a.items() if k not in timing}=={k:v for k,v in b.items() if k not in timing}
        assert a["constraint_violations"]==0
        assert a["completed"]+a["unserved"]==26
        assert 0<=a["parking_utilization"]<=1
        assert 0<=a["scheduled_staff_utilization"]<=1
        assert np.isfinite(a["retrieval_p95_seconds"])


def test_research_bundle_rejects_untrusted_bytes(tmp_path):
    (tmp_path/"eta-seconds.txt").write_text("unknown bytes")
    manifest = {
        "source":"synthetic_research","release_status":"research_only","feature_schema_version":"pit-1",
        "eta":{"features":["utc_hour"],"models":{"seconds":{"filename":"eta-seconds.txt","sha256":"missing"}}},
    }
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="integrity"):
        load_native(tmp_path,"eta","seconds")
    manifest["feature_schema_version"]="legacy"
    (tmp_path/"manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match="Incompatible"):
        load_native(tmp_path,"eta","seconds")
