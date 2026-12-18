"""Read-only JoRDKS collector archive and decoded flightlog inspection."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
from .rdks import sample
from .telemetry import Series

COUNTERS=("rx_decoded_total","rx_renault_total","rx_tpms_total","rx_queue_drops",
          "pattern_trains_total","flightlog_write_errors","flightlog_sensor_invalid")
MAX_BYTES=16*1024*1024
MAX_ROWS=100000

def load(path):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES: raise ValueError("RDKS archive too large")
    if p.suffix.lower()==".jsonl":
        with p.open(encoding="utf-8-sig") as f:
            rows=[]
            for line in f:
                if not line.strip():continue
                if len(rows)>=MAX_ROWS:raise ValueError("Too many RDKS rows")
                rows.append(json.loads(line))
    else:
        rows=json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:
        raise ValueError("Expected bounded RDKS records")
    return rows

def warning_category(error):
    # Return fixed categories only; never export private addresses or URLs.
    if not isinstance(error,str):return "unknown"
    e=error.lower()
    if "no route to host" in e:return "no_route"
    if "network is unreachable" in e:return "network_unreachable"
    if "connection refused" in e:return "connection_refused"
    if "timed out" in e or "timeouterror" in e:return "timeout"
    return "other"

def analyze(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:
        raise ValueError("Expected bounded RDKS records")
    kinds=Counter(); warnings=Counter(); models=Counter(); sensors={}; statuses=[]; invalid=0
    for i,r in enumerate(rows):
        if not isinstance(r,dict):raise ValueError("Invalid archive record")
        if "observed_at" in r and "kind" in r:
            kind=r["kind"];d=r.get("data")
            if not isinstance(kind,str) or not isinstance(d,dict):
                raise ValueError("Invalid collector record")
            dt=datetime.fromisoformat(r["observed_at"])
            if dt.utcoffset() is None:raise ValueError("Archive timestamp needs timezone")
            kinds[kind]+=1
            if kind=="collector_warning":warnings[warning_category(d.get("error"))]+=1
            if kind=="status_snapshot":
                status={"index":i,"timestamp":dt.timestamp()}
                for key in (*COUNTERS,"uptime_seconds"):
                    value=d.get(key)
                    if type(value) is int and value>=0:status[key]=value
                statuses.append(status)
            continue
        d=r.get("decoded_json",r)
        if not isinstance(d,dict):
            invalid+=1;continue
        model=d.get("model")
        if not isinstance(model,str):
            kinds["non_sensor_record"]+=1;continue
        models[model]+=1
        if model!="Renault-0435R":continue
        try:s=sample(r)
        except ValueError:
            invalid+=1;continue
        sensors.setdefault(s["id"],[]).append(s)
    summary={}
    for ident,ss in sensors.items():
        summary[ident]={"samples":len(ss),"position":None,
                        "pressure_kpa_min":min(x["pressure_kPa"] for x in ss),
                        "pressure_kpa_max":max(x["pressure_kPa"] for x in ss)}
    resets=0
    for a,b in zip(statuses,statuses[1:]):
        if "uptime_seconds" in a and "uptime_seconds" in b and b["uptime_seconds"]<a["uptime_seconds"]:
            resets+=1
    return {"records":len(rows),"event_kinds":dict(kinds),"decoded_models":dict(models),
            "collector_warning_categories":dict(warnings),"invalid_decoded_samples":invalid,"sensors":summary,"status_snapshots":len(statuses),
            "uptime_decreases":resets,
            "note":"Collector events and counters are not tire measurements; no wheel assignment or RF validation."}, statuses

def series(statuses):
    result=[]
    for key in COUNTERS:
        if any(key in r for r in statuses):
            points=[];prev=None
            for r in statuses:
                if prev is not None and ("uptime_seconds" in prev and "uptime_seconds" in r and r["uptime_seconds"]<prev["uptime_seconds"]
                    or key in prev and key in r and r[key]<prev[key]):
                    points.append((r["index"],None))
                points.append((r["index"],r.get(key)));prev=r
            result.append(Series(key,"Zähler","Archiv-Ereignisindex",tuple(points)))
    return result
