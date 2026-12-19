"""Portable observation rules; manual applicability, no component verdict."""
import json
from pathlib import Path
from . import datasets,quality

def evaluate(data,profile,*,conditions_confirmed=False):
    d=datasets.validate(data)
    if not isinstance(profile,dict) or profile.get("schema")!="jodiag.dataset_rules.v1" or profile.get("kind")!=d["kind"]:raise ValueError("Profile schema or provenance mismatch")
    if profile.get("source_format")!=d["source_format"]:raise ValueError("Source format mismatch")
    for k in ("source","conditions"):
        if not isinstance(profile.get(k),str) or not profile[k].strip() or len(profile[k])>1000:raise ValueError("Explicit source and conditions required")
    rules=profile.get("rules")
    if not isinstance(rules,list) or not 1<=len(rules)<=64:raise ValueError("Invalid rule count")
    signals={(s.label,s.unit,s.axis):s for s in datasets.series(d)}
    seen=set();findings=[]
    for r in rules:
        if not isinstance(r,dict) or set(r)!={"label","unit","axis","lower","upper","max_step","flat_samples","min_samples","max_gap"}:raise ValueError("Invalid rule")
        for k in ("label","unit","axis"):
            if not isinstance(r[k],str) or not r[k].strip():raise ValueError("Invalid channel key")
        key=(r["label"],r["unit"],r["axis"])
        if key in seen:raise ValueError("Duplicate rule")
        seen.add(key)
        if type(r["min_samples"]) is not int or not 2<=r["min_samples"]<=100000 or not quality.finite(r["max_gap"]) or r["max_gap"]<=0:raise ValueError("Invalid sample criteria")
        # Validate rule configuration even when channel is absent.
        from .telemetry import Series
        kwargs={k:r[k] for k in ("lower","upper","max_step","flat_samples")}
        quality.inspect(Series(*key,()),**kwargs)
        reasons=[];s=signals.get(key)
        if conditions_confirmed is not True:reasons.append("conditions_unconfirmed")
        if s is None:reasons.append("channel_missing")
        else:
            if len(s.points)<r["min_samples"] or any(v is None for _,v in s.points):reasons.append("insufficient_complete_samples")
            if any(not 0<b[0]-a[0]<=r["max_gap"] for a,b in zip(s.points,s.points[1:])):reasons.append("sampling_gap_or_duplicate")
        result={"channel":key[0],"unit":key[1],"axis":key[2],"status":"not_evaluable","reasons":reasons}
        if not reasons:
            obs=quality.inspect(s,**kwargs)["observations"]
            result.update(status="observations_present" if obs else "no_configured_observation",observations=obs)
        findings.append(result)
    return {"kind":d["kind"],"source_sha256":d["source_sha256"],"rule_source":profile["source"],"conditions":profile["conditions"],
            "findings":findings,"repair_verified":False,"note":"Manually associated observation criteria; no manufacturer scope or component verdict implied."}

def load(path):
    p=Path(path)
    if p.stat().st_size>1024*1024:raise ValueError("Rule profile too large")
    return json.loads(p.read_text(encoding="utf-8-sig"))
