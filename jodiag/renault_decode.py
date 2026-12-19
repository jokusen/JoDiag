"""Offline CanZE numeric extraction from explicit recorded payloads, never transmits."""
import math
import json
from pathlib import Path
import re
from .canze_catalog import load as load_catalog
from .telemetry import Series

def decode_field(d,payload):
    lo,hi=d["start_bit"],d["end_bit"]
    width=hi-lo+1
    if d["field_type"] not in (0,0x100) or not 1<=width<=63:
        return None,"unsupported_field_type_or_width"
    if hi>=len(payload)*8:
        return None,"short_payload"
    raw=(int.from_bytes(payload,"big")>>(len(payload)*8-1-hi))&((1<<width)-1)
    # Upstream Message.java treats all-ones fields >=5 bits as unavailable.
    if width>=5 and raw==(1<<width)-1:
        return None,"unavailable"
    if d["field_type"]==0x100 and raw&(1<<(width-1)):raw-=1<<width
    val=(raw-d["offset"])*d["resolution"]
    if not math.isfinite(val):return None,"nonfinite"
    return val,"ok"

def load_payloads(path,variant):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Recording too large")
    doc=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(doc,dict) or doc.get("schema")!="jodiag.renault.payloads.v1" or doc.get("variant")!=variant:
        raise ValueError("Explicit matching variant and payload format required")
    if doc.get("kind") not in ("recorded","simulation") or not isinstance(doc.get("source"),str) or not doc["source"].strip():
        raise ValueError("Explicit provenance required")
    rows=doc.get("samples")
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise ValueError("Invalid sample count")
    prev=-1
    for row in rows:
        if not isinstance(row,dict):raise ValueError("Invalid sample")
        t=row.get("time_s");ident=row.get("id");data=row.get("payload");kind=row.get("kind")
        if type(t) not in (int,float) or not math.isfinite(t) or t<0 or t<prev:raise ValueError("Invalid time")
        if not isinstance(ident,str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})",ident) or int(ident,16)>(0x7ff if len(ident)==3 else 0x1fffffff):
            raise ValueError("Invalid CAN identifier")
        if kind not in ("passive","reassembled_read_response") or not isinstance(data,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){0,4094}",data):
            raise ValueError("Explicit payload type and hex bytes required")
        if kind=="passive" and len(bytes.fromhex(data))>8:raise ValueError("Only classic CAN passive frames supported")
        prev=t
    return doc

def decode(catalog,doc):
    if catalog["variant"]!=doc["variant"]:raise ValueError("Variant mismatch")
    by_id={};ambiguous=set(catalog["ambiguous_sids"])
    for d in catalog["definitions"]:
        if d["sid"] not in ambiguous:
            by_id.setdefault(int(d["frame_id"],16),[]).append(d)
    output=[];unknown=0;total=0
    for row in doc["samples"]:
        payload=bytes.fromhex(row["payload"]);matches=[]
        for d in by_id.get(int(row["id"],16),[]):
            if row["kind"]=="passive":
                if d["kind"]!="passive_definition":continue
            elif d["kind"]!="read_definition" or not payload.hex().upper().startswith(d["response_prefix"]):continue
            value,status=decode_field(d,payload)
            matches.append({"sid":d["sid"],"name":d["name"],"unit":d["unit"],"value":value,"status":status})
        if not matches:unknown+=1
        output.append({"time_s":row["time_s"],"id":row["id"],"fields":matches})
        total+=len(matches)
        if total>1000000:raise ValueError("Too many decoded observations")
    return {"kind":doc["kind"],"source":doc["source"],"variant":doc["variant"],"catalog_sha256":catalog["sha256"],
            "samples":output,"unmatched_samples":unknown,"note":"Source-defined offline values; no verified vehicle identity, scaling or health judgment."}

def series(decoded):
    groups={}
    for row in decoded["samples"]:
        for f in row["fields"]:
            key=(f["sid"],f["name"],f["unit"])
            groups.setdefault(key,[]).append((row["time_s"],f["value"]))
    prefix="SIMULATION / " if decoded["kind"]=="simulation" else ""
    return [Series(prefix+sid+" / "+name,unit,"Aufzeichnungszeit [s]",tuple(points))
            for (sid,name,unit),points in groups.items()]
