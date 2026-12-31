"""Proposed JoMeasure file interchange. No electrical interface or calibration claims."""
import json
import math
from pathlib import Path
from .telemetry import Series

UNITS={"V","mV","A","mA","Ohm","kOhm","Hz","kHz","W","°C","dB","dBV","s","ms"}
def load(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Measurement file too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))
def _is_finite_number(value):
    if type(value) not in (int,float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False

def validate(data):
    if not isinstance(data,dict) or data.get("schema")!="jodiag.measure.v1":
        raise ValueError("Unknown measurement format")
    if data.get("kind") not in ("simulation","recorded"):
        raise ValueError("Explicit measurement kind required")
    for key in ("source","calibration_status"):
        if not isinstance(data.get(key),str) or not data[key].strip():raise ValueError("Missing "+key)
    if data["calibration_status"] not in ("not_applicable","unverified","documented_by_source"):
        raise ValueError("Unknown calibration status")
    if data["kind"]=="simulation" and data["calibration_status"]!="not_applicable":
        raise ValueError("Simulation is not calibrated hardware")
    channels=data.get("channels")
    if not isinstance(channels,dict) or not 1<=len(channels)<=64:
        raise ValueError("Invalid channel count")
    for k,unit in channels.items():
        if (not isinstance(k,str) or not k.strip() or len(k)>100 or k=="time_s"
                or not isinstance(unit,str) or unit not in UNITS):
            raise ValueError("Invalid channel or unit")
    rows=data.get("samples")
    if not isinstance(rows,list) or not 1<=len(rows)<=100000:raise ValueError("Invalid measurement count")
    if len(rows)*len(channels)>1000000:raise ValueError("Too many projected chart points")
    prev=-1
    for r in rows:
        if not isinstance(r,dict) or set(r)-{"time_s"}-channels.keys():raise ValueError("Unknown channel")
        t=r.get("time_s")
        if not _is_finite_number(t) or t<0 or t<prev:
            raise ValueError("Invalid time")
        prev=t
        for k,v in r.items():
            if k!="time_s" and v is not None and not _is_finite_number(v):
                raise ValueError("Invalid measurement")
    return data
def series(data):
    d=validate(data)
    return [Series(k,u,"Zeit [s]",tuple((r["time_s"],r.get(k)) for r in d["samples"]))
            for k,u in d["channels"].items()]
def analyze(data):
    d=validate(data);out={}
    for s in series(d):
        vals=[v for _,v in s.points if v is not None]
        out[s.label]={"unit":s.unit,"observed":len(vals),"missing":len(s.points)-len(vals),
                      "min":min(vals) if vals else None,"max":max(vals) if vals else None}
    return {"kind":d["kind"],"source":d["source"],"calibration_status":d["calibration_status"],
            "channels":out,"note":"Imported source claims only; no hardware or calibration qualification."}
