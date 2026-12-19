"""Explicit offline CSV converter for external measurement instruments.
No claim of a native JoMeasure hardware export or calibration.
"""
import csv
from pathlib import Path
from .measure_import import validate

def convert(path,*,source,kind,calibration_status,time_column,time_factor,channels,delimiter=","):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("CSV too large")
    if delimiter not in (",",";","\t") or time_factor not in (1,.001,.000001) or type(time_factor) is bool:raise ValueError("Explicit delimiter and time unit required")
    if not isinstance(channels,dict) or not 1<=len(channels)<=64 or time_column in channels:
        raise ValueError("Select distinct time and measurement columns")
    rows=[]
    with p.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f,delimiter=delimiter)
        header=reader.fieldnames or []
        if len(header)!=len(set(header)) or time_column not in header or not set(channels)<=set(header):raise ValueError("Invalid or missing column")
        for r in reader:
            if None in r or any(v is None for v in r.values()):raise ValueError("Malformed CSV row")
            t=float(r[time_column])*time_factor
            row={"time_s":t}
            for c in channels:
                v=r[c].strip();row[c]=float(v) if v else None
            rows.append(row)
            if len(rows)>100000 or len(rows)*len(channels)>1000000:raise ValueError("CSV sample limit")
    return validate({"schema":"jodiag.measure.v1","source":source,"kind":kind,"calibration_status":calibration_status,"channels":channels,"samples":rows})
