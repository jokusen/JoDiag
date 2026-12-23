"""Explainable offline event-window review, not a component diagnosis.

Use only revealed observations; compare phases without interpolation or
assuming simultaneous ECU updates. Reuse the existing knowledge catalog.
"""
from collections import Counter
import statistics
import math

from . import event_study as e, knowledge, quality

CHANNELS={
    "010D":("Geschwindigkeit","km/h",5.),
    "010C":("Drehzahl","rpm",300.),
    "0104":("Motorlast","%",10.),
    "010B":("Saugrohrdruck","kPa",15.),
    "0111":("Drosselklappe","%",5.),
    "0105":("Kühlmitteltemperatur","degC",4.),
}
# Review heuristics, not manufacturer limits. A sparse channel never
# establishes stable behavior or excludes a fault.
MIN_PHASE_SAMPLES=2
MAX_STEP_AGE_S=15.
CARD_IDS={"pressure_change":("air_path","throttle"),
          "temperature_change":("coolant",)}


def _phase(rows):
    vals=[r["value"] for r in rows if r["value"] is not None]
    return {"observations":len(rows),"valid":len(vals),"missing":len(rows)-len(vals),
            "min":min(vals,default=None),"max":max(vals,default=None),
            "median":statistics.median(vals) if len(vals)>=MIN_PHASE_SAMPLES else None,
            "first_available_s":rows[0]["available_s"] if rows else None,
            "last_available_s":rows[-1]["available_s"] if rows else None}


def _steps(rows,threshold):
    previous=None
    changes=[]
    for r in rows:
        if r["value"] is None:
            previous=None
            continue
        if previous is not None:
            gap=r["available_s"]-previous["available_s"]
            delta=r["value"]-previous["value"]
            if 0<gap<=MAX_STEP_AGE_S and abs(delta)>=threshold:
                changes.append({"from_available_s":previous["available_s"],
                                "to_available_s":r["available_s"],"delta":delta})
        previous=r
    return changes


def review_event(event):
    kind=event.get("kind")
    pid=event.get("pid")
    if kind not in CARD_IDS or pid not in e.RULES or e.RULES[pid][2]!=kind:
        raise ValueError("Unknown event type")
    start,trigger,end=(event.get(k) for k in ("start_s","trigger_s","end_s"))
    old_t=event.get("previous_available_s")
    old,new=event.get("previous_value"),event.get("trigger_value")
    if (not all(quality.finite(x) for x in (start,trigger,end,old_t,old,new))
            or not 0<=start<=trigger<end
            or not math.isclose(start,max(0.,trigger-e.PRE_S),abs_tol=1e-8)
            or not math.isclose(end,trigger+e.POST_S,abs_tol=1e-8)
            or not 0<=old_t<trigger or not 0<trigger-old_t<=e.RULES[pid][1]
            or abs(new-old)<e.RULES[pid][0]
            or not quality.finite(event.get("delta"))
            or event["delta"]!=new-old
            or type(event.get("post_window_complete")) is not bool):
        raise ValueError("Invalid event bounds or trigger")
    rows=event.get("observations")
    if not isinstance(rows,list) or not 1<=len(rows)<=128:
        raise ValueError("Invalid event observations")
    previous=-1.
    trigger_matches=0
    by_pid={k:[] for k in CHANNELS}
    for r in rows:
        cmd=r.get("pid")
        req,avail,v=(r.get(k) for k in ("requested_s","available_s","value"))
        if (cmd not in CHANNELS or not quality.finite(req) or not quality.finite(avail)
                or not 0<=req<=avail or not start<=avail<=end
                or avail<=previous or (v is not None and not quality.finite(v))):
            raise ValueError("Invalid event observation")
        previous=avail
        if cmd==pid and avail==trigger and v==new:trigger_matches+=1
        by_pid[cmd].append(r)
    if trigger_matches!=1:raise ValueError("Missing or ambiguous trigger observation")
    earlier=[r for r in by_pid[pid] if r["available_s"]<trigger]
    if old_t>=start:
        if not earlier or (earlier[-1]["available_s"],earlier[-1]["value"])!=(old_t,old):
            raise ValueError("Trigger predecessor differs")
    elif earlier:
        raise ValueError("Unexpected trigger predecessor in window")

    channels=[]
    associations=[]
    for cmd,(label,unit,threshold) in CHANNELS.items():
        samples=by_pid[cmd]
        pre=_phase([r for r in samples if r["available_s"]<trigger])
        post=_phase([r for r in samples if r["available_s"]>=trigger])
        enough=(pre["median"] is not None and post["median"] is not None
                and not (pre["missing"] or post["missing"]) and event["post_window_complete"])
        delta=post["median"]-pre["median"] if enough else None
        changes=_steps(samples,threshold)
        # Intersect observed change brackets, not inferred physical event times.
        overlap=[c for c in changes if max(c["from_available_s"],old_t)
                 <min(c["to_available_s"],trigger)]
        if cmd!=pid and overlap:
            associations.append({"pid":cmd,"label":label,"unit":unit,
                                 "kind":"overlapping_observation_brackets",
                                 "steps":overlap,"causal_relation_verified":False})
        channels.append({"pid":cmd,"label":label,"unit":unit,"pre":pre,"post":post,
                         "median_delta":delta,"comparison":"usable_for_descriptive_review" if enough else "insufficient_context",
                         "shift":("increase" if delta>=threshold else "decrease" if delta<=-threshold
                                  else "below_review_threshold") if enough else "unknown",
                         "review_threshold":threshold,"observed_steps":changes})
    cards={c["id"]:c for c in knowledge.catalog()}
    checks=[{k:cards[card][k] for k in ("id","title","scope","conditions","checks","sources")}
            for card in CARD_IDS[kind]]
    return {"kind":kind,"pid":pid,"trigger_s":trigger,"trigger_delta":new-old,
            "trigger_observation_bracket_s":[old_t,trigger],
            "post_window_complete":event["post_window_complete"],
            "channels":channels,"associations":associations,
            "context_channels_insufficient":[c["pid"] for c in channels if c["comparison"]=="insufficient_context"],
            "inspection_references":checks,
            "assessment":"observation_review_only","fault_cause_verified":False,
            "note":"Asynchrone Beobachtungen; überlappende Zeitintervalle sind kein Nachweis gleichzeitiger Sensoränderungen oder einer Ursache. Keine Bauteilfreigabe."}


def review(report):
    if (report.get("kind")!="simulation" or report.get("road_qualified") is not False
            or report.get("vehicle_requests_sent")!=0
            or report.get("reference_kind") not in ("synthetic","synthetic_event_trace","external_historical_recording")):
        raise ValueError("Offline replay report required")
    events=report.get("event_review",{}).get("events")
    if not isinstance(events,list) or len(events)>360:
        raise ValueError("Invalid event list")
    reviewed=[review_event(event) for event in events]
    return {"schema":"jodiag.event_diagnostic_review.v1","kind":"simulation",
            "reference_kind":report["reference_kind"],"reference_sha256":report.get("reference_sha256"),
            "event_count":len(reviewed),"events":reviewed,
            "event_types":dict(Counter(r["kind"] for r in reviewed)),
            "events_with_overlapping_observations":sum(bool(r["associations"]) for r in reviewed),
            "events_with_insufficient_context":sum(bool(r["context_channels_insufficient"]) for r in reviewed),
            "causal_conclusions":0,"vehicle_requests_sent":0,"road_qualified":False}
