"""Manufacturer-independent local passive CAN / reassembled-response profiles.
No live commands, no DBC guessing and no bundled proprietary definitions.
"""
import json
from pathlib import Path
import math
import re
from .can_stream import valid_id
from .telemetry import Series
from .ddt_offline import extract

def validate(p):
    if not isinstance(p,dict) or p.get("schema")!="jodiag.signals.v1" or p.get("kind") not in ("simulation","source_reference"):
        raise ValueError("Explicit profile schema and provenance required")
    for k in ("manufacturer","variant","revision","source","bus"):
        if not isinstance(p.get(k),str) or not p[k].strip() or len(p[k])>500:raise ValueError("Missing "+k)
    fields=p.get("signals")
    if not isinstance(fields,list) or not 1<=len(fields)<=64:raise ValueError("Invalid signal count")
    names=set()
    for f in fields:
        if not isinstance(f,dict) or set(f)!={"name","unit","id","prefix","offset","bit_offset","bits","endian","signed","factor","offset_value","invalid_raw"}:raise ValueError("Invalid signal fields")
        for k in ("name","unit"):
            if not isinstance(f[k],str) or not f[k].strip() or len(f[k])>100:raise ValueError("Invalid label")
        if f["name"] in names:raise ValueError("Duplicate signal name")
        names.add(f["name"])
        if not valid_id(f["id"]):raise ValueError("Invalid CAN ID")
        prefix=f["prefix"]
        if prefix is not None and (not isinstance(prefix,str) or not re.fullmatch(r"(?:61[0-9A-F]{2}|62[0-9A-F]{4})",prefix)):raise ValueError("Explicit read response prefix required")
        if any(type(f[k]) is not int for k in ("offset","bit_offset","bits")) or not 1<=f["bits"]<=32 or not 0<=f["bit_offset"]<=7 or f["offset"]<0:raise ValueError("Invalid field position")
        n=(f["bits"]+f["bit_offset"]+7)//8
        if f["offset"]+n>(8 if prefix is None else 4095) or (prefix and f["offset"]<len(prefix)//2):raise ValueError("Field outside data")
        if f["endian"] not in ("big","little") or type(f["signed"]) is not bool or (f["endian"]=="little" and n>1 and (f["bit_offset"] or f["bits"]%8)):raise ValueError("Unsupported endian layout")
        if any(type(f[k]) not in (int,float) or not math.isfinite(f[k]) for k in ("factor","offset_value")):raise ValueError("Invalid scale")
        invalid=f["invalid_raw"]
        lo=-(1<<(f["bits"]-1)) if f["signed"] else 0;hi=(1<<(f["bits"]-int(f["signed"])))-1
        if not isinstance(invalid,list) or len(invalid)>64 or any(type(v) is not int or not lo<=v<=hi for v in invalid):raise ValueError("Invalid missing-value definition")
    return p

def load(path):
    p=Path(path)
    if p.stat().st_size>1024*1024:raise ValueError("Profile too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def decode(profile,stream,*,scope_confirmed=False,reassembled=None):
    p=validate(profile)
    if scope_confirmed is not True:raise ValueError("Confirm actual manufacturer, variant, revision and source association")
    if (p["kind"]=="simulation")!=(stream["kind"]=="simulation"):raise ValueError("Do not mix simulated and real profiles")
    if reassembled is not None and (reassembled["source_sha256"]!=stream["sha256"] or reassembled["kind"]!=stream["kind"] or reassembled["bus"]!=p["bus"]):raise ValueError("Mismatched response evidence")
    out=[];channels=[]
    if len(stream["frames"])*len(p["signals"])>1000000:raise ValueError("Select smaller capture/profile")
    for f in p["signals"]:
        if f["prefix"] is None:
            rows=[(r["time_s"],r["data"]) for r in stream["frames"] if r["bus"]==p["bus"] and r["id"]==f["id"]]
        else:
            if reassembled is None or f["id"] not in reassembled["selected_ids"]:raise ValueError("Selected ISO-TP response evidence required")
            rows=[(r["time_s"],r["payload"]) for r in reassembled["responses"] if r["id"]==f["id"] and r["payload"].replace(" ","").startswith(f["prefix"])]
        points=[];missing=0
        n=(f["bits"]+f["bit_offset"]+7)//8
        for t,raw in rows:
            b=bytes.fromhex(raw);v=None
            if len(b)>=f["offset"]+n:
                r=extract(b,{"first_byte":f["offset"]+1,"bytes":n,"bits":f["bits"],"bit_offset":f["bit_offset"],"endian":f["endian"],"signed":f["signed"]})
                if r not in f["invalid_raw"]:
                    v=r*f["factor"]+f["offset_value"]
                    if not math.isfinite(v):raise ValueError("Nonfinite measurement")
            if v is None:missing+=1
            points.append((t,v))
        # Unobserved frames cannot be detected from passive log; no fabricated timeline.
        channels.append({"name":f["name"],"unit":f["unit"],"samples":len(points),"missing":missing})
        if points:out.append(Series(f["name"],f["unit"],"CAN-Aufzeichnung [s]",tuple(points)))
    return out,{"kind":stream["kind"],"profile_source":p["source"],"scope":{k:p[k] for k in ("manufacturer","variant","revision","bus")},
                "source_sha256":stream["sha256"],"channels":channels,"identity_verified":False,
                "note":"Manual scope association, passive observations only; absent frames not counted as zero."}
