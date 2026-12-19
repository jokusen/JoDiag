"""Scoped local diagnostic limits. No manufacturer limits inferred or bundled."""
import json
import math
from pathlib import Path
import re
from .telemetry import obd_series
from .quality import inspect,finite
from .knowledge import context
from .database import FIELDS

SCHEMA="jodiag.reference.v1"
SCOPES=("project","address","DiagVersion","Supplier","Soft","Version","protocol")
def scope(data):
    if not isinstance(data,dict) or set(data)!=set(SCOPES):raise ValueError("Exact project, ECU identity and protocol required")
    if any(not isinstance(v,str) or not v.strip() or len(v)>100 for v in data.values()):raise ValueError("Invalid scope")
    if not re.fullmatch(r"[0-9A-F]{2}",data["address"]) or data["protocol"] not in ("kwp_fast","kwp_slow"):raise ValueError("Explicit KWP source required")
    return {k:v.strip().casefold() for k,v in data.items()}

def validate(p):
    if not isinstance(p,dict) or p.get("schema")!=SCHEMA or p.get("kind") not in ("simulation","manufacturer_reference"):
        raise ValueError("Explicit reference schema and provenance required")
    scope(p["scope"])
    for k in ("source","conditions_note"):
        if not isinstance(p.get(k),str) or not p[k].strip() or len(p[k])>2000:raise ValueError("Missing "+k)
    conditions=p["conditions"]
    if not isinstance(conditions,dict) or set(conditions)!={"rpm","coolant_c","normal_closed_loop"}:raise ValueError("Explicit operating conditions required")
    for k in ("rpm","coolant_c"):
        r=conditions[k]
        if not isinstance(r,list) or len(r)!=2 or not all(finite(v) for v in r) or r[0]>r[1]:raise ValueError("Invalid condition range")
    if type(conditions["normal_closed_loop"]) is not bool:raise ValueError("Explicit loop condition required")
    rules=p["rules"]
    if not isinstance(rules,list) or not 1<=len(rules)<=64:raise ValueError("Invalid rules")
    seen=set()
    for r in rules:
        if not isinstance(r,dict) or set(r)!={"channel","unit","lower","upper","min_samples","max_gap_s"}:raise ValueError("Invalid rule fields")
        for k in ("channel","unit"):
            if not isinstance(r[k],str) or not r[k].strip() or len(r[k])>100:raise ValueError("Invalid "+k)
        if r["channel"] in seen:raise ValueError("Duplicate rule")
        seen.add(r["channel"])
        if not all(finite(r[k]) for k in ("lower","upper","max_gap_s")) or r["lower"]>r["upper"] or r["max_gap_s"]<=0 or type(r["min_samples"]) is not int or not 2<=r["min_samples"]<=10000:raise ValueError("Invalid rule limits")
    return p

def load(path):
    p=Path(path)
    if p.stat().st_size>1024*1024:raise ValueError("Reference too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def evaluate(transactions,profile,observed_scope,*,kind,conditions_confirmed=False):
    p=validate(profile)
    if kind not in ("recorded","simulation") or (p["kind"]=="simulation")!=(kind=="simulation"):raise ValueError("Do not mix simulated and real references")
    if scope(p["scope"])!=scope(observed_scope):raise ValueError("ECU scope mismatch")
    ecu=p["scope"]["address"];s=obd_series(transactions)
    channels={(x.label,x.unit):x for x in s}
    if len(channels)!=len(s):raise ValueError("Ambiguous measurement channels")
    blockers=[]
    if conditions_confirmed is not True:blockers.append("manual_conditions_not_confirmed")
    if not transactions or any(t.get("protocol")!=p["scope"]["protocol"] or t.get("target") not in (None,ecu) for t in transactions):blockers.append("protocol_or_target_mismatch")
    for key,label,unit in (("rpm","Motordrehzahl","U/min"),("coolant_c","Kühlmitteltemperatur","°C")):
        x=channels.get((ecu+" / "+label,unit))
        lo,hi=p["conditions"][key]
        if x is None or len(x.points)<2 or any(v is None or not lo<=v<=hi for _,v in x.points):blockers.append(key+"_condition_unconfirmed")
    if p["conditions"]["normal_closed_loop"] and context(transactions,ecu)["fuel_system_1_states"]!=["closed_loop"]:
        blockers.append("normal_closed_loop_unconfirmed")
    findings=[]
    for rule in p["rules"]:
        x=channels.get((ecu+" / "+rule["channel"],rule["unit"]))
        reasons=list(blockers)
        if x is None:reasons.append("channel_missing")
        else:
            if x.axis!="Zeit seit Sitzungsbeginn [s]":reasons.append("time_axis_missing")
            if len(x.points)<rule["min_samples"] or any(v is None for _,v in x.points):reasons.append("insufficient_complete_samples")
            if any(not 0<b[0]-a[0]<=rule["max_gap_s"] for a,b in zip(x.points,x.points[1:])):reasons.append("sampling_gap")
        item={"channel":rule["channel"],"unit":rule["unit"],"status":"not_evaluable","reasons":reasons}
        if not reasons:
            observations=inspect(x,lower=rule["lower"],upper=rule["upper"])["observations"]
            item.update(status="outside_reference" if observations else "within_reference",observations=observations)
        findings.append(item)
    return {"source":p["source"],"kind":kind,"scope":p["scope"],"conditions_note":p["conditions_note"],"findings":findings,
            "identity_verified":False,"repair_verified":False,"note":"Manually associated scope and session-wide asynchronous conditions; not proof of simultaneous state or component health."}
