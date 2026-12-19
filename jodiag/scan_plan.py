"""Offline review queue from an ECU comparison, not an executable scan."""
from collections import Counter
import re

def build(comparison):
    if not isinstance(comparison,dict) or comparison.get("schema")!="jodiag.ecu_comparison.v1":
        raise ValueError("Select an ECU comparison report")
    if comparison.get("live_scan_authorized") is not False or comparison.get("vehicle_requests_sent")!=0:
        raise ValueError("Expected offline comparison")
    scope=comparison.get("scope")
    if not isinstance(scope,str) or not scope.strip() or len(scope)>256:
        raise ValueError("Explicit source scope required")
    rows=comparison.get("rows")
    if not isinstance(rows,list) or not 1<=len(rows)<=256:raise ValueError("Invalid candidate count")
    result=[];seen=set()
    for r in rows:
        t=r["transport"];q=r["request"];a=r["response"];status=r["status"]
        if t not in ("kwp","can") or not all(isinstance(v,str) and re.fullmatch(r"[0-9A-F]{1,8}",v) for v in (q,a)):
            raise ValueError("Invalid candidate address")
        if t=="kwp" and (len(q)!=2 or q!=a):raise ValueError("Invalid physical KWP pair")
        if t=="can" and (not all(0<int(v,16)<=0x1fffffff for v in (q,a)) or q==a):
            raise ValueError("Invalid CAN pair")
        key=(t,q,a)
        if key in seen:raise ValueError("Duplicate candidate")
        seen.add(key)
        if status not in ("named_candidate","metadata_candidate","conflicting_names","unmapped"):
            raise ValueError("Unknown comparison status")
        names=r["names"]
        if not isinstance(names,list) or any(not isinstance(n,str) or len(n)>256 for n in names):
            raise ValueError("Invalid candidate names")
        if type(r["observed_count"]) is not int or r["observed_count"]<1:raise ValueError("Invalid observation count")
        steps=["Fahrzeugvariante und Kommunikationsweg bestätigen","Exakte ECU-Softwarekennung lesen und mit lokaler Quelle abgleichen",
               "Lesedefinitionen und Sitzungsabschluss prüfen","Fehlerspeicher und ausgewählte Messwerte getrennt prüfen"]
        state="identity_review_required" if status=="named_candidate" else "source_review_required"
        result.append({"transport":t,"request":q,"response":a,"names":names,"reference_status":status,
                       "observed_count":r["observed_count"],"state":state,"review_steps":steps,
                       "ecu_revision_verified":False,"automatic_execution":False})
    return {"schema":"jodiag.scan_plan.v1","kind":"offline_review","scope":scope,
            "observation_kind":comparison.get("observation_kind"),"candidates":result,
            "counts":dict(Counter(r["state"] for r in result)),
            "vehicle_requests_sent":0,"live_scan_authorized":False,
            "note":"Review only; even named candidates require live identity and independently checked read definitions. No claim of complete equipment inventory."}
