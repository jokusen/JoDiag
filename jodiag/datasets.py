"""Portable offline dataset, common time-series envelope with source fingerprints."""
import hashlib
import json
from pathlib import Path
import math
import re
from .telemetry import Series,obd_series
from . import measure_import,ev
from .live import replay_recording

SCHEMA="jodiag.dataset.v1"
MAX_BYTES=16*1024*1024
FORMATS={"obd_recording","external_measure","ev_recording"}

def validate(d):
    if not isinstance(d,dict) or set(d)!={"schema","kind","source_format","source_name","source_sha256","context","channels"} or d["schema"]!=SCHEMA:raise ValueError("Invalid dataset envelope")
    if d["kind"] not in ("recorded","simulation") or d["source_format"] not in FORMATS:raise ValueError("Explicit data provenance required")
    if not isinstance(d["source_name"],str) or not d["source_name"].strip() or len(d["source_name"])>255 or not isinstance(d["source_sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",d["source_sha256"]):raise ValueError("Invalid source fingerprint")
    if not isinstance(d["context"],dict):raise ValueError("Invalid source context")
    json.dumps(d["context"],allow_nan=False)
    rows=d["channels"]
    if not isinstance(rows,list) or not 1<=len(rows)<=1024:raise ValueError("No channels or channel limit exceeded")
    seen=set();total=0
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"label","unit","axis","points"}:raise ValueError("Invalid channel")
        for k in ("label","unit","axis"):
            if not isinstance(r[k],str) or not r[k].strip() or len(r[k])>500:raise ValueError("Invalid channel metadata")
        key=(r["label"],r["unit"],r["axis"])
        if key in seen:raise ValueError("Ambiguous channel")
        seen.add(key)
        if not isinstance(r["points"],list) or not r["points"]:raise ValueError("Empty channel")
        total+=len(r["points"])
        if total>1000000:raise ValueError("Point limit exceeded")
        prev=-1
        for p in r["points"]:
            if not isinstance(p,list) or len(p)!=2:raise ValueError("Invalid point")
            x,y=p
            if type(x) not in (int,float) or not math.isfinite(x) or x<0 or x<prev or (y is not None and (type(y) not in (int,float) or not math.isfinite(y))):raise ValueError("Invalid point value or chronology")
            prev=x
    return d

def convert(path,source_format,*,kind):
    p=Path(path)
    if source_format not in FORMATS or kind not in ("recorded","simulation"):raise ValueError("Select source format and provenance")
    if p.stat().st_size>MAX_BYTES:raise ValueError("Source too large")
    raw=p.read_bytes()
    if len(raw)>MAX_BYTES:raise ValueError("Source too large")
    h=hashlib.sha256(raw).hexdigest()
    if source_format=="obd_recording":
        rows=replay_recording(p);channels=obd_series(rows)
        context={"provenance":"operator_asserted","protocols":sorted({r.get("protocol","legacy_can") for r in rows}),"transaction_count":len(rows)}
    else:
        mod=measure_import if source_format=="external_measure" else ev
        data=mod.validate(json.loads(raw.decode("utf-8-sig")))
        if kind!=data["kind"]:raise ValueError("Provenance mismatch")
        channels=mod.series(data)
        context={k:data[k] for k in ("source","calibration_status","vehicle_variant","current_sign","power_sign") if k in data}
    if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError("Source changed during import")
    return validate({"schema":SCHEMA,"kind":kind,"source_format":source_format,"source_name":p.name,"source_sha256":h,"context":context,
        "channels":[{"label":s.label,"unit":s.unit,"axis":s.axis,"points":[list(pt) for pt in s.points]} for s in channels]})

def series(d):
    return [Series(r["label"],r["unit"],r["axis"],tuple(tuple(p) for p in r["points"])) for r in validate(d)["channels"]]

def summary(d):
    rows=[]
    for s in series(d):
        values=[y for _,y in s.points if y is not None]
        rows.append({"channel":s.label,"unit":s.unit,"axis":s.axis,"samples":len(s.points),"missing":len(s.points)-len(values),"min":min(values) if values else None,"max":max(values) if values else None})
    return {"kind":d["kind"],"source_format":d["source_format"],"source_sha256":d["source_sha256"],"context":d["context"],"channels":rows,"note":"Derived offline dataset, not original evidence or verified identity."}

def save(path,d):
    p=Path(path)
    raw=json.dumps(validate(d),ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
    if p.suffix.lower()!=".json" or len(raw)>MAX_BYTES:raise ValueError("Invalid dataset destination or size")
    with p.open("xb") as f:f.write(raw)
    return p

def load(path):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("Dataset too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))
