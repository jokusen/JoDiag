"""Explicit offline CSV mapping, not manufacturer protocol reverse engineering."""
import csv
import json
import math
from pathlib import Path
from .lpg import CHANNELS, MODES, MAX_FILE, MAX_ROWS

# Only transparent unit conversion; absolute/differential references never inferred.
UNITS={k:{v:1.0} for k,v in CHANNELS.items()}
for k in ("gas_pressure_absolute_kpa","manifold_pressure_absolute_kpa"):
    UNITS[k].update({"bar absolute":100.0,"mbar absolute":.1})
UNITS["gas_pressure_differential_kpa"].update({"bar differential":100.0,"mbar differential":.1})
UNITS["time_s"]={"s":1.0,"ms":.001}

def convert(path, config):
    p=Path(path)
    if p.stat().st_size>MAX_FILE:raise ValueError("Log too large")
    if not isinstance(config,dict) or config.get("schema")!="jodiag.lpg.mapping.v1":
        raise ValueError("Unknown mapping schema")
    delimiter=config.get("delimiter",",");decimal=config.get("decimal",".")
    if delimiter not in (",",";","\t") or decimal not in (".",",") or delimiter==decimal:
        raise ValueError("Invalid CSV format")
    mapping=config.get("columns");modes=config.get("fuel_modes")
    if not isinstance(mapping,dict) or not {"time_s","fuel_mode"}<=mapping.keys() or not mapping.keys()<=UNITS.keys()|{"fuel_mode"}:
        raise ValueError("Explicit columns required")
    if not isinstance(modes,dict) or not modes or any(v not in MODES for v in modes.values()):
        raise ValueError("Explicit fuel modes required")
    used=set()
    for k,m in mapping.items():
        if not isinstance(m,dict) or not isinstance(m.get("column"),str) or not m["column"] or m["column"] in used:
            raise ValueError("Invalid or repeated source column")
        used.add(m["column"])
        if k!="fuel_mode" and m.get("unit") not in UNITS[k]:
            raise ValueError("Unverified unit or pressure reference: "+k)
    rows=[];prev=-1
    with p.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f,delimiter=delimiter)
        names=reader.fieldnames or []
        if len(set(names))!=len(names) or not used<=set(names):raise ValueError("Missing or repeated CSV column")
        for raw in reader:
            if len(rows)>=MAX_ROWS or None in raw or any(v is None for v in raw.values()):
                raise ValueError("Invalid CSV row")
            row={}
            for k,m in mapping.items():
                v=raw[m["column"]].strip()
                if k=="fuel_mode":
                    if v not in modes:raise ValueError("Unknown fuel mode")
                    row[k]=modes[v];continue
                if not v and k!="time_s":continue
                if decimal==",":
                    if "." in v:raise ValueError("Unexpected decimal format")
                    v=v.replace(",",".")
                n=float(v)*UNITS[k][m["unit"]]
                if not math.isfinite(n):raise ValueError("Non-finite measurement")
                if k in ("time_s","rpm","petrol_injection_ms","gas_injection_ms","gas_pressure_absolute_kpa","manifold_pressure_absolute_kpa","battery_v") and n<0:
                    raise ValueError("Negative non-negative measurement")
                row[k]=n
            if row["time_s"]<prev:raise ValueError("Non-monotonic time")
            prev=row["time_s"];rows.append(row)
    if not rows:raise ValueError("Empty LPG log")
    return rows

def read_mapping(path):
    p=Path(path)
    if p.stat().st_size>1024*1024:raise ValueError("Mapping too large")
    return json.loads(p.read_text(encoding="utf-8-sig"))
