"""Offline normalized LPG/CNG telemetry. Not a vendor protocol or calibration tool."""
import csv
import math
from pathlib import Path
from statistics import median

MAX_FILE=16*1024*1024
MAX_ROWS=100000
REQUIRED={"time_s","fuel_mode"}
CHANNELS={
    "rpm":"rpm",
    "petrol_injection_ms":"ms",
    "gas_injection_ms":"ms",
    "gas_pressure_absolute_kpa":"kPa absolute",
    "gas_pressure_differential_kpa":"kPa differential",
    "manifold_pressure_absolute_kpa":"kPa absolute",
    "gas_temperature_c":"°C",
    "reducer_temperature_c":"°C",
    "battery_v":"V",
    "stft_pct":"%",
    "ltft_pct":"%",
}
MODES={"petrol","lpg","cng","switching","unknown"}

def load_csv(path):
    p=Path(path)
    if p.stat().st_size>MAX_FILE:raise ValueError("LPG log too large")
    with p.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        names=reader.fieldnames or []
        if len(set(names))!=len(names) or not REQUIRED.issubset(names) or set(names)-REQUIRED-CHANNELS.keys():
            raise ValueError("Expected normalized headers with explicit units and pressure reference")
        rows=[]; previous=-1
        for line in reader:
            if len(rows)>=MAX_ROWS or None in line or any(v is None for v in line.values()):
                raise ValueError("Invalid or oversized CSV")
            mode=line["fuel_mode"].strip().lower()
            if mode not in MODES:raise ValueError("Unknown fuel mode")
            try:
                t=float(line["time_s"])
                values={k:float(line[k]) for k in CHANNELS if k in line and line[k].strip()}
            except ValueError as exc:raise ValueError("Invalid numeric sample") from exc
            if not math.isfinite(t) or t<0 or t<previous or not all(math.isfinite(v) for v in values.values()):
                raise ValueError("Non-finite or non-monotonic sample")
            if any(values[k]<0 for k in ("rpm","petrol_injection_ms","gas_injection_ms","gas_pressure_absolute_kpa","manifold_pressure_absolute_kpa","battery_v") if k in values):
                raise ValueError("Negative non-negative channel")
            previous=t
            rows.append({"time_s":t,"fuel_mode":mode,**values})
    if not rows:raise ValueError("Empty LPG log")
    return rows

def summarize(rows):
    if not rows:raise ValueError("Empty LPG log")
    result={}
    for mode in sorted({r["fuel_mode"] for r in rows}):
        selected=[r for r in rows if r["fuel_mode"]==mode]
        stats={}
        for k,unit in CHANNELS.items():
            vals=[r[k] for r in selected if k in r]
            if vals:stats[k]={"unit":unit,"n":len(vals),"min":min(vals),"median":median(vals),"max":max(vals)}
        result[mode]={"samples":len(selected),"channels":stats}
    return {"samples":len(rows),"duration_s":rows[-1]["time_s"]-rows[0]["time_s"],
            "by_fuel_mode":result,"calibration_recommendations":False,
            "note":"Descriptive statistics only; operating conditions may differ."}
