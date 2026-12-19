"""CanZE DataLogger 13-column headerless log, source revision e9554a6."""
from datetime import datetime
import math
from pathlib import Path
import re
from .canze_log import NUMERIC, MAX_BYTES, MAX_ROWS
from .telemetry import Series

COLUMNS=("epoch_ms_shift8","phone_datetime","real_speed","dc_power_variable",
         "soc_print","dc_voltage_print","dc_current_print","pedal_print","torque_print",
         "odometer_int","real_speed_duplicate","consumption_calculated","range_int")
PRINTED=("soc_print","dc_voltage_print","dc_current_print","pedal_print","torque_print")

def load(path):
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("CanZE data log too large")
    rows=[];origin=None;prev=None
    with p.open(encoding="utf-8-sig") as f:
        for i,line in enumerate(f,1):
            if len(rows)>=MAX_ROWS:raise ValueError("Too many CanZE data rows")
            parts=line.rstrip("\r\n").split(";")
            if len(parts)!=len(COLUMNS):raise ValueError(f"Expected 13 CanZE DataLogger columns at line {i}")
            row=dict(zip(COLUMNS,parts))
            ts=row["epoch_ms_shift8"]
            if not re.fullmatch(r"[0-9]{1,14}",ts):raise ValueError("Invalid shifted epoch timestamp")
            tick=int(ts)
            if prev is not None and tick<prev:raise ValueError("Clock moves backwards")
            if origin is None:origin=tick
            prev=tick
            datetime.strptime(row["phone_datetime"],"%Y-%m-%d-%H-%M-%S")
            row["time_s"]=(tick-origin)*.256
            rows.append(row)
    if not rows:raise ValueError("Empty CanZE data log")
    return rows

def printed(raw):
    # getPrintValue() emits numeric value followed by a space and unit.
    v,sep,unit=raw.partition(" ")
    if not sep or not unit.strip():return None,None
    if v in ("NaN","Nan","null",""):return None,unit
    if not NUMERIC.fullmatch(v):return None,unit
    n=float(v)
    if not math.isfinite(n):raise ValueError("Non-finite printed value")
    return n,unit

def series(rows):
    result=[]
    for field in PRINTED:
        values=[printed(r[field]) for r in rows]
        units={unit for value,unit in values if unit is not None}
        if len(units)>16 or (len(result)+len(units))*len(rows)>1000000:
            raise ValueError("Too many projected CanZE chart points")
        # Never combine differing printed units in the same graph.
        for unit in sorted(units):
            points=tuple((r["time_s"],v if u==unit else None) for r,(v,u) in zip(rows,values))
            if any(v is not None for _,v in points):
                result.append(Series(field,unit,"Zeit aus Logger-Takt [s]",points))
    return result

def analyze(rows):
    return {"format":"CanZE DataLogger (13 columns)","samples":len(rows),
            "duration_s":rows[-1]["time_s"],"timestamp_resolution_ms":256,
            "columns":list(COLUMNS),"chart_channels":[{"name":s.label,"unit":s.unit} for s in series(rows)],
            "note":"Only explicit printed units plotted. Cached fields may be stale; dc_power_variable can contain different quantities. No simultaneous EV snapshots or model-specific diagnosis inferred."}
