"""Read-only CanZE FieldLogger interchange (source revision e9554a6)."""
from datetime import datetime
import math
from pathlib import Path
import re
from collections import Counter
from .telemetry import Series

HEADER="Datetime,SID,Name,Value,Unit"
MAX_BYTES=16*1024*1024
MAX_ROWS=100000
NUMERIC=re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")

def load(path):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("CanZE log too large")
    rows=[];prev=None;origin=None
    with p.open(encoding="utf-8-sig") as f:
        if f.readline().rstrip("\r\n")!=HEADER:
            raise ValueError("Expected CanZE FieldLogger header; other CanZE formats not supported")
        for line_no,line in enumerate(f,2):
            if len(rows)>=MAX_ROWS:raise ValueError("Too many CanZE samples")
            # Java FieldLogger writes unquoted comma-separated fields.
            parts=line.rstrip("\r\n").split(",")
            if len(parts)!=5:raise ValueError(f"Ambiguous CanZE row {line_no}: unescaped comma or wrong column count")
            stamp,sid,name,raw,unit=parts
            if not re.fullmatch(r"[0-9]{17}",stamp) or not sid.strip() or not name.strip():
                raise ValueError(f"Invalid CanZE row {line_no}")
            dt=datetime.strptime(stamp,"%Y%m%d%H%M%S%f")
            if prev is not None and dt<prev:
                raise ValueError("Phone clock moves backwards; split recording before import")
            if origin is None:origin=dt
            prev=dt
            value=None
            if NUMERIC.fullmatch(raw) and unit:
                value=float(raw)
                if not math.isfinite(value):raise ValueError("Non-finite CanZE number")
            rows.append({"time_s":(dt-origin).total_seconds(),"phone_timestamp":stamp,
                         "sid":sid,"name":name,"unit":unit,"raw":raw,"value":value})
    if not rows:raise ValueError("Empty CanZE field log")
    return rows

def analyze(rows):
    groups=Counter((r["sid"],r["name"],r["unit"]) for r in rows)
    missing=Counter((r["sid"],r["name"],r["unit"]) for r in rows if r["value"] is None)
    if len(groups)>2048:raise ValueError("Too many CanZE channels")
    return {"format":"CanZE FieldLogger","samples":len(rows),"clock":"phone-local, timezone unknown",
            "channels":[{"sid":sid,"name":name,"unit":unit,"rows":n,
                         "numeric_rows":n-missing[(sid,name,unit)]} for (sid,name,unit),n in groups.items()],
            "note":"Asynchronous source fields; no cell snapshot, OEM scaling, absolute timestamp or vehicle identity inferred."}

def series(rows):
    analyze(rows)
    groups={}
    for r in rows:
        key=(r["sid"],r["name"],r["unit"])
        groups.setdefault(key,[]).append((r["time_s"],r["value"]))
    return [Series(sid+" / "+name,unit,"Telefonzeit relativ [s]",tuple(points))
            for (sid,name,unit),points in groups.items() if any(v is not None for _,v in points)]
