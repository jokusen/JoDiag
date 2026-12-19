"""Offline normalized EV battery snapshots. No vehicle requests or OEM DID assumptions."""
import json
import math
from pathlib import Path
from .telemetry import Series

FIELDS={
    "soc_user_pct":("%",0,100), "soc_real_pct":("%",0,100),
    "soh_pct":("%",0,None), "pack_voltage_v":("V",0,None),
    "pack_current_a":("A",None,None), "pack_temperature_c":("°C",None,None),
    "charge_power_kw":("kW",None,None), "available_energy_kwh":("kWh",0,None),
    "aux_voltage_v":("V",0,None),
}
def number(value,lo=None,hi=None):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError("Invalid numeric sample")
    if (lo is not None and value<lo) or (hi is not None and value>hi):
        raise ValueError("Numeric value outside schema range")
    return value

def load(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("EV data too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def validate(data):
    if not isinstance(data,dict) or data.get("schema")!="jodiag.ev.v1":
        raise ValueError("Unknown EV schema")
    if data.get("kind") not in ("recorded","simulation"):
        raise ValueError("Explicit data kind required")
    for k in ("source","vehicle_variant","current_sign","power_sign"):
        if not isinstance(data.get(k),str) or not data[k].strip():raise ValueError("Missing "+k)
    for k in ("current_sign","power_sign"):
        if data[k] not in ("positive_charge","positive_discharge","unknown"):
            raise ValueError("Unknown sign convention")
    rows=data.get("samples")
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise ValueError("Invalid sample count")
    count=data.get("expected_cells")
    if count is not None and (type(count) is not int or not 1<=count<=512):
        raise ValueError("Invalid expected cell count")
    prev=-1
    for row in rows:
        if not isinstance(row,dict) or set(row)-set(FIELDS)-{"time_s","cells_v","modules_c"}:
            raise ValueError("Unknown EV sample field")
        t=number(row.get("time_s"),0)
        if t<prev:raise ValueError("Nonmonotonic EV time")
        prev=t
        for k,(_,lo,hi) in FIELDS.items():
            if k in row and row[k] is not None:number(row[k],lo,hi)
        for k in ("cells_v","modules_c"):
            if k not in row:continue
            v=row[k]
            if not isinstance(v,dict) or len(v)>512:raise ValueError("Invalid indexed samples")
            for idx,val in v.items():
                if not isinstance(idx,str) or not idx.isascii() or not idx.isdigit() or not 1<=int(idx)<=512 or str(int(idx))!=idx:
                    raise ValueError("Invalid channel index")
                if k=="cells_v" and count is not None and int(idx)>count:raise ValueError("Cell outside declared count")
                if val is not None:number(val,0 if k=="cells_v" else None)
    ids=sum(len({idx for row in rows for idx in row.get(key,{})}) for key in ("cells_v","modules_c"))
    if len(rows)*(len(FIELDS)+ids+1)>1000000:raise ValueError("Too many projected chart points")
    return data

def cell_stats(row,count):
    cells={int(k):v for k,v in row.get("cells_v",{}).items() if v is not None}
    if not cells:return {"observed_cells":0,"expected_cells":count,"complete":False,"delta_mv":None}
    lo=min(cells,key=cells.get);hi=max(cells,key=cells.get)
    return {"observed_cells":len(cells),"expected_cells":count,
            "complete":count is not None and len(cells)==count,
            "lowest_cell":lo,"lowest_v":cells[lo],"highest_cell":hi,"highest_v":cells[hi],
            "delta_mv":round((cells[hi]-cells[lo])*1000,6) if len(cells)>=2 else None}

def analyze(data):
    data=validate(data);rows=data["samples"];count=data.get("expected_cells")
    snapshots=[{"time_s":r["time_s"],**cell_stats(r,count)} for r in rows]
    return {"kind":data["kind"],"source":data["source"],"vehicle_variant":data["vehicle_variant"],
            "current_sign":data["current_sign"],"power_sign":data["power_sign"],
            "samples":len(rows),"cell_snapshots":snapshots,
            "last_measurements":{k:rows[-1].get(k) for k in FIELDS},
            "note":"Observed values only. Partial cell spread is not whole-pack spread or a health verdict."}

def series(data):
    data=validate(data);rows=data["samples"]
    result=[Series(k,unit,"Zeit [s]",tuple((r["time_s"],r.get(k)) for r in rows))
            for k,(unit,_,_) in FIELDS.items() if any(r.get(k) is not None for r in rows)]
    for key,unit in (("cells_v","V"),("modules_c","°C")):
        ids=sorted({idx for r in rows for idx in r.get(key,{})},key=int)
        result.extend(Series(key+"/"+idx,unit,"Zeit [s]",tuple((r["time_s"],r.get(key,{}).get(idx)) for r in rows)) for idx in ids)
    if any("cells_v" in r for r in rows):
        result.append(Series("Zellspreizung (vollständige Sätze)","mV","Zeit [s]",
                             tuple((r["time_s"],s["delta_mv"] if s["complete"] else None)
                                   for r in rows for s in [cell_stats(r,data.get("expected_cells"))])))
    return result
