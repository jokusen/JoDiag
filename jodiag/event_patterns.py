"""Offline recurrence study of observed event windows, not fault frequency.

Replays explicitly selected sources with the same model and rule set.
Identical selected trace content is counted once, irrespective of filename.
Distinct files or synthetic traces do not establish independent journeys.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

from . import adaptive_study as a, event_study as e, event_review as r, quality

MAX_SOURCES=16
MAX_CONTEXT_AGE=10.
RULESET="event_patterns_v1"


def fingerprint(trace):
    # Hash only the normalized selected time/value content. File metadata,
    # export names and equivalent integer/float encodings cannot inflate counts.
    digest=hashlib.sha256()
    for t,values in trace.frames:
        row=[float(t),[[k,float(v)] for k,v in sorted(values.items())
                       if k in r.CHANNELS and quality.finite(v)]]
        digest.update((json.dumps(row,separators=(",",":"),allow_nan=False)+"\n").encode())
    return digest.hexdigest()


def context(event):
    trigger=event["trigger_s"]
    selected={}
    for pid in (a.SPEED,a.RPM,a.TEMP):
        rows=[x for x in event["observations"] if x["pid"]==pid
              and x["available_s"]<=trigger]
        fresh=[x for x in rows if trigger-x["available_s"]<=MAX_CONTEXT_AGE]
        # Never reach past a missing latest observation.
        selected[pid]=fresh[-1] if fresh and fresh[-1]["value"] is not None else None
    speed,rpm,temp=(selected[k] for k in (a.SPEED,a.RPM,a.TEMP))
    rpm_value=rpm["value"] if rpm else None
    temp_value=temp["value"] if temp else None
    rpm_band=(int(rpm_value//500)*500 if rpm_value is not None and rpm_value>=0 else None)
    temp_band=("below_65" if temp_value<65 else "65_or_above") if temp_value is not None else "unknown"
    movement="unknown"
    if rpm_value==0:
        movement="engine_stopped"
    elif rpm_value is not None and rpm_value>0 and speed and speed["value"]>=0:
        if speed["value"]==0:
            movement="stationary_observed"
        else:
            samples=[x for x in event["observations"] if x["pid"]==a.SPEED
                     and x["available_s"]<=trigger]
            if len(samples)>=2:
                p,q=samples[-2:]
                if (p["value"] is not None and p["value"]>=0
                        and 0<q["available_s"]-p["available_s"]<=8):
                    delta=q["value"]-p["value"]
                    movement="speed_rising" if delta>=5 else "speed_falling" if delta<=-5 else "small_speed_change"
    return {"movement":movement,"rpm_band_lower":rpm_band,"temperature_band":temp_band,
            "context_observations":selected,
            "context_complete":movement!="unknown" and rpm_band is not None and temp_band!="unknown"}


def study(traces,scenario="nominal"):
    if not isinstance(traces,(tuple,list)) or not 1<=len(traces)<=MAX_SOURCES:
        raise ValueError("Select 1–16 offline sources")
    if scenario not in a.study.SCENARIOS:raise ValueError("Unknown latency scenario")
    kinds={t.kind for t in traces}
    if not kinds<= {"synthetic","synthetic_event_trace","external_historical_recording"}:
        raise ValueError("Unsupported reference provenance")
    if "external_historical_recording" in kinds and len(kinds)!=1:
        raise ValueError("Do not mix simulated and historical sources")
    groups=defaultdict(list)
    seen=set()
    summaries=[]
    duplicates=0
    unknown=0
    for trace in traces:
        source=fingerprint(trace)
        if source in seen:
            duplicates+=1
            continue
        seen.add(source)
        report=a.replay(trace,scenario,events=True)
        reviewed=r.review(report)
        events=report["event_review"]["events"]
        summaries.append({"trace_sha256":source,"reference_sha256":getattr(trace,"sha",None),
                          "duration_s":trace.times[-1],"events":len(events),
                          "suppressed_triggers":report["event_review"]["suppressed_triggers"]})
        for event,review in zip(events,reviewed["events"]):
            c=context(event)
            if not c["context_complete"]:unknown+=1
            direction="increase" if event["delta"]>0 else "decrease"
            key=(event["kind"],direction,c["movement"],c["rpm_band_lower"],c["temperature_band"])
            groups[key].append({"source":source,"trigger_s":event["trigger_s"],
                                "delta":event["delta"],"context":c,
                                "post_window_complete":review["post_window_complete"],
                                "insufficient_channels":review["context_channels_insufficient"]})
    patterns=[]
    for key,items in sorted(groups.items(),key=lambda x:repr(x[0])):
        kind,direction,movement,rpm,temp=key
        unique=len({x["source"] for x in items})
        complete=movement!="unknown" and rpm is not None and temp!="unknown"
        status=("context_incomplete" if not complete else
                "repeated_across_distinct_traces" if unique>1 else
                "repeated_within_trace" if len(items)>1 else "single_observation")
        patterns.append({"kind":kind,"direction":direction,"movement":movement,
                         "rpm_band_lower":rpm,"rpm_band_upper_exclusive":rpm+500 if rpm is not None else None,
                         "temperature_band":temp,"occurrences":len(items),"distinct_traces":unique,
                         "status":status,"observations":items,"fault_cause_verified":False})
    return {"schema":"jodiag.event_patterns.v1","ruleset":RULESET,
            "kind":"simulation","reference_kind":"external_historical_recording" if "external_historical_recording" in kinds else "synthetic",
            "scenario":scenario,"selected_sources":len(traces),"distinct_traces":len(seen),
            "duplicate_traces_skipped":duplicates,"sources":summaries,
            "observations":sum(len(x) for x in groups.values()),"incomplete_context_events":unknown,
            "patterns":patterns,"cross_trace_patterns":sum(p["status"]=="repeated_across_distinct_traces" for p in patterns),
            "independent_journeys_verified":False,"vehicle_identity_verified":False,
            "condition_exposure_measured":False,"fault_frequency_estimated":False,
            "causal_conclusions":0,"vehicle_requests_sent":0,"road_qualified":False,
            "note":"Counts detected model events, not all changes; cooldown, sampling and exposure affect counts. Trace hashes do not establish distinct journeys. Context is asynchronous and heuristic."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv",action="append",type=Path,help="Explicit private CSV; repeat for same manually selected vehicle group")
    parser.add_argument("--scenario",choices=a.study.SCENARIOS,default="nominal")
    args=parser.parse_args()
    if args.csv:
        if len(args.csv)>MAX_SOURCES:parser.error("At most 16 sources")
        traces=[a.csv_trace(p) for p in args.csv]
    else:
        traces=[e.synthetic_trace(900),e.synthetic_trace(1080)]
    print(json.dumps(study(traces,args.scenario),indent=2,allow_nan=False))

if __name__=="__main__":main()
