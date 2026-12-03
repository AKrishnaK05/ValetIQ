"""Train and evaluate versioned synthetic research models. Never deploy from this CLI."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
from time import monotonic

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from data_engineering.event_contract import decode, encode, validate
from machine_learning.point_in_time import (
    DEMAND_FEATURES, HORIZONS, SCHEMA_VERSION, demand_features, demand_label,
    parked_label, temporal_partition,
)

SEED = 42
PARAMETERS = {"n_estimators": 100, "learning_rate": 0.05, "num_leaves": 15, "random_state": SEED,
              "n_jobs": 2, "verbosity": -1, "deterministic": True, "force_col_wise": True}


def load_events(path):
    events = {}
    for line in path.read_bytes().splitlines():
        event = validate(decode(line))
        if not event["is_synthetic"]:
            raise ValueError("Only canonical synthetic input is approved for training")
        key = event["event_id"]
        if key in events and encode(events[key]) != encode(event):
            raise ValueError("Conflicting event identifiers")
        events[key] = event
    return sorted(events.values(), key=lambda e: (e["event_timestamp"],e["event_id"]))


def dataset(events, start, end, train_end, validation_end):
    arrivals, requests, sessions = defaultdict(list), defaultdict(list), defaultdict(dict)
    for event in events:
        business, kind = event["business_id"], event["event_type"]
        occurred, available = (datetime.fromisoformat(event[k]) for k in ("event_timestamp","recorded_at"))
        if kind == "vehicle.requested":
            arrivals[business].append((occurred, available))
        if kind == "retrieval.requested":
            requests[business].append((occurred, available))
        sessions[(business,event["aggregate_id"])].setdefault(kind,(occurred,available,event["payload"]))
    demand, eta, departure = [], [], []
    for business, history in arrivals.items():
        origin = start + timedelta(days=8)
        while origin < end:
            label_end = origin + timedelta(minutes=120)
            part = temporal_partition(origin,label_end,train_end,validation_end,end)
            if part:
                labels_available = {"train":train_end,"validation":validation_end,"test":end}[part]
                # A closed future occurrence interval is usable only if its known late records arrived before the split.
                if all(available < labels_available for occurred,available in history if origin < occurred <= label_end):
                    demand.append({"group":business,"split":part, **demand_features(origin,history),
                                   **{f"y{m}":demand_label(origin,m,history,end,labels_available) for m in HORIZONS}})
            origin += timedelta(hours=1)
    for (business,_), lifecycle in sessions.items():
        park, request, ready = (lifecycle.get(kind) for kind in
                                ("vehicle.parked","retrieval.requested","vehicle.ready"))
        if request and ready and ready[0]>=request[0] and "session.cancelled" not in lifecycle:
            origin = request[0]
            part = temporal_partition(origin,max(ready[0],ready[1]),train_end,validation_end,end)
            if part and origin>=start:
                facility = park[2]["facility_id"] if park and park[1]<=origin else "unknown"
                recent = sum(origin-timedelta(minutes=10)<t<origin and a<=origin for t,a in requests[business])
                eta.append({"group":facility,"split":part,"utc_hour":origin.hour,"utc_weekday":origin.weekday(),
                            "recent_requests_10m":recent,"seconds":(ready[0]-origin).total_seconds()})
        if not park:
            continue
        for minutes in (15,30,60,120,240):
            origin = park[0]+timedelta(minutes=minutes)
            label_end = origin+timedelta(hours=1)
            if request and request[0] <= label_end:
                label_end = max(label_end, request[1])
            competing = any(kind in lifecycle and lifecycle[kind][0]<=label_end
                            for kind in ("session.cancelled","vehicle.handed_over")) and not request
            part = temporal_partition(origin,label_end,train_end,validation_end,end)
            if part and origin>=max(start,park[1]) and not competing:
                labels = {f"y{h}":parked_label(origin,request[0] if request else None,h,end) for h in (15,30,60)}
                if all(value is not None for value in labels.values()):
                    departure.append({"group":business,"split":part,"utc_hour":origin.hour,"utc_weekday":origin.weekday(),
                                      "elapsed_minutes":minutes,**labels})
    return pd.DataFrame(demand),pd.DataFrame(eta),pd.DataFrame(departure)


def score(y,p):
    y,p = np.asarray(y),np.asarray(p)
    if not len(y):
        return {"n":0}
    errors = p-y
    absolute = abs(errors)
    return {"n":len(y),"mae":float(absolute.mean()),"rmse":float(np.sqrt(np.mean(errors**2))),
            "wape":float(absolute.sum()/abs(y).sum()) if abs(y).sum() else None,
            "bias":float(errors.mean()),"underprediction_rate":float(np.mean(errors<0)),
            "overprediction_rate":float(np.mean(errors>0)),
            **{f"p{q}_absolute_error":float(np.percentile(absolute,q)) for q in (50,90,95)}}


def classification(y,p):
    y,p = np.asarray(y),np.asarray(p)
    if not len(y):
        return {"n":0}
    selected = p>=0.5
    tp = np.sum(selected & (y==1))
    return {"n":len(y),"prevalence":float(y.mean()),
            "roc_auc":roc_auc_score(y,p) if len(set(y))==2 else None,
            "pr_auc":average_precision_score(y,p) if len(set(y))==2 else None,
            "brier":float(np.mean((p-y)**2)),"precision":float(tp/selected.sum()) if selected.any() else None,
            "recall":float(tp/y.sum()) if y.sum() else None,
            "calibration":[{"n":int(mask.sum()),"mean_prediction":float(p[mask].mean()),
                            "observed_rate":float(y[mask].mean())}
                           for lower in np.arange(0,1,0.2)
                           if (mask := ((p>=lower)&((p<lower+0.2) if lower<0.8 else (p<=1)))).any()]}


def fit(frame, features, labels, kind, destination):
    train, validation, test = (frame.loc[frame.split==s].reset_index(drop=True) for s in ("train","validation","test"))
    if min(len(train),len(validation),len(test)) == 0:
        raise ValueError(f"Insufficient {kind} observations in at least one split")
    columns = list(features)
    predictions, models, metrics = {}, {}, {}
    for label in labels:
        if kind == "departure" and train[label].nunique()<2:
            raise ValueError(f"Only one class in training for {label}")
        estimator = (lgb.LGBMClassifier if kind=="departure" else lgb.LGBMRegressor)(**PARAMETERS)
        fit_options = {} if kind=="eta" else {
            "eval_set":[(validation[columns],validation[label])],
            "callbacks":[lgb.early_stopping(12,verbose=False)],
        }
        estimator.fit(train[columns],train[label],**fit_options)
        predict = estimator.predict if kind!="departure" else lambda x: estimator.predict_proba(x)[:,1]
        predictions[label] = np.maximum(0,predict(test[columns]))
        if kind=="eta":
            val_pred = np.maximum(0,predict(validation[columns]))
            residuals = np.sort(abs(validation[label].to_numpy()-val_pred))
            index = min(len(residuals),math.ceil((len(residuals)+1)*0.90))-1
            metrics["interval_radius_seconds"] = float(residuals[index])
        model_path = destination / f"{kind}-{label}.txt"
        estimator.booster_.save_model(str(model_path))
        models[label] = {"filename":model_path.name,"sha256":hashlib.sha256(model_path.read_bytes()).hexdigest(),
                         "bytes":model_path.stat().st_size,"best_iteration":estimator.booster_.current_iteration()}
    stage = np.maximum.accumulate(np.array(list(predictions.values())),axis=0) if kind!="eta" else list(predictions.values())
    for label,p in zip(labels,stage):
        y = test[label].to_numpy()
        evaluate = classification if kind=="departure" else score
        if kind=="demand":
            horizon = int(label[1:])
            historical = train.groupby(["utc_hour","utc_weekday"])[label].mean()
            calendar = [historical.get((r.utc_hour,r.utc_weekday),train[label].mean()) for r in test.itertuples()]
            methods = {"historical_mean":np.full(len(test),train[label].mean()),"calendar":calendar,
                       "seasonal_naive":test.previous_week*horizon/60,"rolling_hour":test.recent_hour*horizon/60}
        elif kind=="eta":
            pair = train.groupby("group")[label].mean()
            queue = train.groupby("recent_requests_10m")[label].median()
            methods = {"facility_mean":test.group.map(pair).fillna(train[label].mean()),
                       "historical_median":np.full(len(test),train[label].median()),
                       "queue_median":test.recent_requests_10m.map(queue).fillna(train[label].median())}
        else:
            stay = train.groupby("elapsed_minutes")[label].mean()
            methods = {"elapsed_empirical":test.elapsed_minutes.map(stay).fillna(train[label].mean())}
        entry = metrics[label] = {"lightgbm":evaluate(y,p), **{k:evaluate(y,v) for k,v in methods.items()},
                                  "by_group":{str(key):evaluate(y[idx],p[idx]) for key,idx in test.groupby("group").indices.items()}}
        if kind=="demand":
            masks = {"zero":y==0,"positive":y>0,"peak_18_22_utc":test.utc_hour.between(18,22).to_numpy()}
            entry["slices"] = {name:score(y[mask],p[mask]) for name,mask in masks.items()}
        if kind=="eta":
            radius = metrics["interval_radius_seconds"]
            low = np.maximum(0,p-radius)
            covered = (low<=y)&(y<=p+radius)
            entry["coverage"] = float(covered.mean())
            entry["mean_interval_width_seconds"] = float(np.mean(p+radius-low))
            entry["coverage_by_facility"] = {str(key):float(covered[idx].mean())
                                               for key,idx in test.groupby("group").indices.items()}
            entry["workload_slices"] = {str(key):score(y[idx],p[idx])
                                         for key,idx in test.groupby("recent_requests_10m").indices.items()}
    return {"rows":{"train":len(train),"validation":len(validation),"test":len(test)},
            "features":columns,"models":models,"metrics":metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events",type=Path)
    parser.add_argument("output",type=Path)
    for name in ("start","train-end","validation-end","end"):
        parser.add_argument(f"--{name}",type=lambda v:datetime.fromisoformat(v).replace(tzinfo=timezone.utc),required=True)
    args = parser.parse_args()
    if not args.start<args.train_end<args.validation_end<args.end:
        parser.error("Split boundaries must ascend")
    args.output.mkdir(parents=True,exist_ok=False)
    began = monotonic()
    events = load_events(args.events)
    demand,eta,departure = dataset(events,args.start,args.end,args.train_end,args.validation_end)
    manifest = {
        "source":"synthetic_research","release_status":"research_only","feature_schema_version":SCHEMA_VERSION,
        "dataset_sha256":hashlib.sha256(args.events.read_bytes()).hexdigest(),"dataset_bytes":args.events.stat().st_size,
        "unique_events":len(events),"seed":SEED,"parameters":PARAMETERS,
        "split_boundaries":{name:getattr(args,name).isoformat() for name in ("start","train_end","validation_end","end")},
        "training_started_at":datetime.now(timezone.utc).isoformat(),
        "dependencies":{name:version(name) for name in ("lightgbm","numpy","pandas","scikit-learn","scipy")},
        "python":platform.python_version(),
        "label_definitions":{"demand":"arrivals in (origin, origin+h]","eta":"ready minus retrieval request seconds",
                             "departure":"retrieval request in (parked checkpoint, checkpoint+h]"},
        "demand":fit(demand,DEMAND_FEATURES,tuple(f"y{m}" for m in HORIZONS),"demand",args.output),
        "eta":fit(eta,("utc_hour","utc_weekday","recent_requests_10m"),("seconds",),"eta",args.output),
        "departure":fit(departure,("utc_hour","utc_weekday","elapsed_minutes"),("y15","y30","y60"),"departure",args.output),
    }
    manifest["elapsed_seconds"] = round(monotonic()-began,3)
    (args.output/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps({"artifact_directory":str(args.output),"seconds":manifest["elapsed_seconds"],
                      "events":len(events),"rows":{k:manifest[k]["rows"] for k in ("demand","eta","departure")}}))


if __name__=="__main__":
    main()
