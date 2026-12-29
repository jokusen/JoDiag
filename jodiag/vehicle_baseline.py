"""Private per-vehicle empirical reference snapshots, not healthy/OEM limits.

Only manually associated original sources. Compare like acquisition scopes.
No automatic training, hardware access, or fault verdicts.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import statistics

from . import adaptive_study as a, event_review as er, event_patterns as patterns
from . import fleet, kwp_long_logger as l, quality, recording_sync, drive_logger

SCHEMA="jodiag.vehicle_baseline.v1"
MAX_SOURCES=16
MIN_SOURCES=3
MIN_SAMPLES=5
AGES={"010D":10.,"010C":10.,"0105":30.}


def _hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def source(path,format):
    p=Path(path)
    if p.is_symlink():raise ValueError("Select original source")
    if format=="icarsoft_csv":
        trace=a.csv_trace(p)
        return {"kind":"external_historical_recording","scope":{"format":format},
                "source_sha256":trace.sha,"trace_sha256":patterns.fingerprint(trace),
                "frames":trace.frames}
    if format!="kwp_session":raise ValueError("Unknown format")
    report,_=l.analyze(p)
    result=report["result"]
    if (report["kind"]!="recorded" or result is None
            or result["status"]!="duration_limit" or result["close_confirmed"] is not True
            or report["statuses"]!={"ok":report["requests"]}):
        raise ValueError("Select a complete successful recorded KWP session")
    head=json.loads((p/"session.json").read_text())
    if head.get("stationary_only") is not True or head.get("road_qualified") is not False:
        raise ValueError("Only recorded stationary sessions currently supported")
    rows,_=l.read_measurements(p)
    frames=[]
    origin=rows[0]["response_elapsed_s"]
    for row in rows:
        t=row["response_elapsed_s"]-origin
        cmd=row["command"]
        if cmd not in er.CHANNELS:continue
        values=row["records"]
        if len(values)!=1 or values[0].get("ecu")!=head["target"]:
            raise ValueError("Unexpected recorded source")
        v=values[0].get("value")
        if not quality.finite(v):raise ValueError("Invalid recorded value")
        frames.append((t,{cmd:v}))
    if not frames:raise ValueError("No baseline observations")
    return {"kind":"recorded","scope":{"format":format,"target":head["target"],
                "profile":report["profile"],"stationary_only":True,
                "scheduler":report["scheduler"],"periods_s":head["periods_s"]},
            "source_sha256":recording_sync.source_key(p),
            "trace_sha256":_hash([[float(t),{k:float(v) for k,v in values.items()}] for t,values in frames]),
            "frames":frames}


def _buckets(src):
    last={}
    buckets=defaultdict(list)
    excluded=0
    prev=-1.
    for t,values in src["frames"]:
        if not quality.finite(t) or t<prev:raise ValueError("Invalid time axis")
        prev=t
        for pid,v in values.items():
            if pid in AGES:
                if quality.finite(v):last[pid]=(t,v)
                else:last.pop(pid,None)
        # CSV omissions mean unavailable in this displayed frame, not
        # an invitation to carry forward the value across missing frames.
        if src["scope"]["format"]=="icarsoft_csv":
            for pid in AGES.keys()-values.keys():last.pop(pid,None)
        known=all(k in last and 0<=t-last[k][0]<=age for k,age in AGES.items())
        if known:
            speed,rpm,temp=(last[k][1] for k in ("010D","010C","0105"))
            known=speed>=0 and rpm>=0
        for pid,v in values.items():
            if pid not in er.CHANNELS:continue
            if not quality.finite(v) or not known:
                excluded+=1
                continue
            movement="engine_stopped" if rpm==0 else "stationary" if speed==0 else "moving"
            key=(movement,int(rpm//500)*500,int(temp//20)*20,pid)
            buckets[key].append(v)
    return buckets,excluded


def build(vehicle,sources,*,epoch,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm association with the same vehicle and reference epoch")
    fleet.validate({"schema":"jodiag.fleet.v1","vehicles":[vehicle]})
    if not isinstance(epoch,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",epoch):
        raise ValueError("Explicit reference epoch required")
    if not isinstance(sources,(list,tuple)) or not 1<=len(sources)<=MAX_SOURCES:
        raise ValueError("Select 1–16 original sources")
    scope=sources[0]["scope"]
    kind=sources[0]["kind"]
    if kind not in ("recorded","external_historical_recording"):
        raise ValueError("Only recorded reference inputs")
    seen=set()
    original_hashes=set()
    by_key=defaultdict(list)
    receipts=[]
    duplicates=0
    excluded=0
    for src in sources:
        if src["scope"]!=scope or src["kind"]!=kind:
            raise ValueError("Do not mix acquisition scopes")
        if src["trace_sha256"] in seen or src["source_sha256"] in original_hashes:
            duplicates+=1
            continue
        seen.add(src["trace_sha256"])
        original_hashes.add(src["source_sha256"])
        buckets,missing=_buckets(src)
        excluded+=missing
        receipts.append({k:src[k] for k in ("source_sha256","trace_sha256")})
        for key,vals in buckets.items():
            by_key[key].append({"source":src["trace_sha256"],"samples":len(vals),
                                "min":min(vals),"max":max(vals),"median":statistics.median(vals)})
    groups=[]
    for key,items in sorted(by_key.items()):
        movement,rpm,temp,pid=key
        eligible=[x for x in items if x["samples"]>=MIN_SAMPLES]
        # Equal source weight, not a pooled high-rate source dominating.
        groups.append({"key":list(key),"movement":movement,"rpm_band_lower":rpm,
                       "temperature_band_lower_c":temp,"pid":pid,"label":er.CHANNELS[pid][0],
                       "unit":er.CHANNELS[pid][1],"observations":sum(x["samples"] for x in items),
                       "distinct_sources":len(items),"eligible_sources":len(eligible),
                       "source_statistics":items,
                       "observed_min":min(x["min"] for x in eligible) if eligible else None,
                       "observed_max":max(x["max"] for x in eligible) if eligible else None,
                       "median_of_source_medians":statistics.median(x["median"] for x in eligible) if eligible else None,
                       "status":"empirical_comparison_candidate" if len(eligible)>=MIN_SOURCES else "insufficient_reference"})
    return {"schema":SCHEMA,"vehicle_id":vehicle["id"],"epoch":epoch,"kind":kind,
            "acquisition_scope":scope,"sources":receipts,"duplicates_skipped":duplicates,
            "excluded_observations":excluded,"groups":groups,
            "vehicle_identity_verified":False,"independent_journeys_verified":False,
            "healthy_reference_verified":False,"manufacturer_reference":False,
            "fault_cause_verified":False,"vehicle_requests_sent":0,
            "note":"Manually associated observed condition, not healthy limits. Async context, 500 rpm and 20 C bands. Distinct source content need not be distinct journeys."}


def compare(vehicle,reference_sources,candidate,*,epoch,confirmed=False):
    baseline=build(vehicle,reference_sources,epoch=epoch,confirmed=confirmed)
    if candidate["kind"]!=baseline["kind"] or candidate["scope"]!=baseline["acquisition_scope"]:
        raise ValueError("Candidate acquisition scope differs")
    if any(candidate["trace_sha256"]==s["trace_sha256"] or candidate["source_sha256"]==s["source_sha256"]
           for s in baseline["sources"]):
        raise ValueError("Candidate already used in reference")
    groups={tuple(g["key"]):g for g in baseline["groups"]}
    buckets,excluded=_buckets(candidate)
    findings=[]
    for key,vals in sorted(buckets.items()):
        g=groups.get(key)
        status="insufficient_reference"
        med=statistics.median(vals)
        if g is not None and g["status"]=="empirical_comparison_candidate" and len(vals)>=MIN_SAMPLES:
            status="outside_observed_range" if not g["observed_min"]<=med<=g["observed_max"] else "within_observed_range"
        findings.append({"key":list(key),"samples":len(vals),"median":med,"status":status,
                         "reference_min":g["observed_min"] if g else None,
                         "reference_max":g["observed_max"] if g else None})
    return {"schema":"jodiag.vehicle_baseline_comparison.v1","vehicle_id":vehicle["id"],"epoch":epoch,
            "baseline_sha256":_hash(baseline),"candidate_sha256":candidate["source_sha256"],
            "findings":findings,"excluded_observations":excluded,"fault_cause_verified":False,
            "healthy_reference_verified":False,"vehicle_requests_sent":0}


def save(profile):
    # Private content-addressed snapshots only, no overwrite or auto-enrollment.
    if profile.get("schema")!=SCHEMA or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",profile["vehicle_id"]):
        raise ValueError("Expected vehicle baseline")
    private=fleet.default_path().parent
    if not private.is_dir() or private.is_symlink():raise ValueError("Expected private directory")
    root=private/"vehicle-baselines"/profile["vehicle_id"]
    for folder in (root.parent,root):
        if folder.is_symlink():raise ValueError("Unexpected symlink")
        folder.mkdir(mode=0o700,exist_ok=True)
        if not folder.is_dir() or folder.is_symlink():raise ValueError("Expected private directory")
    raw=json.dumps(profile,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False).encode()
    p=root/(hashlib.sha256(raw).hexdigest()+".json")
    if p.exists():
        if p.is_symlink() or p.read_bytes()!=raw:raise ValueError("Existing snapshot differs")
        return p
    with p.open("xb") as f:f.write(raw)
    return p


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vehicle",required=True)
    parser.add_argument("--epoch",required=True)
    parser.add_argument("--format",choices=("kwp_session","icarsoft_csv"),required=True)
    parser.add_argument("--reference",action="append",type=Path,required=True)
    parser.add_argument("--candidate",type=Path)
    parser.add_argument("--confirm-association",action="store_true")
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    if not args.confirm_association:parser.error("Confirm same vehicle and reference epoch")
    if len(args.reference)>MAX_SOURCES:parser.error("Too many references")
    vehicle=next((v for v in fleet.load_fleet() if v["id"]==args.vehicle),None)
    if vehicle is None:parser.error("Unknown private fleet vehicle")
    refs=[source(p,args.format) for p in args.reference]
    if args.candidate:
        if args.save:parser.error("Save only reference snapshots")
        q=compare(vehicle,refs,source(args.candidate,args.format),epoch=args.epoch,confirmed=True)
    else:
        q=build(vehicle,refs,epoch=args.epoch,confirmed=True)
        if args.save:q={**q,"private_snapshot":str(save(q))}
    print(json.dumps(q,ensure_ascii=False,indent=2,allow_nan=False))

if __name__=="__main__":main()
