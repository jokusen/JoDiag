"""Common offline chart model. Units, time basis and missing values stay explicit."""
from dataclasses import dataclass
import math
from .lpg import CHANNELS

@dataclass(frozen=True)
class Series:
    label:str
    unit:str
    axis:str
    points:tuple

def lpg_series(rows):
    return [Series(k,u,"Zeit [s]",tuple((r["time_s"],r.get(k)) for r in rows))
            for k,u in CHANNELS.items() if any(k in r for r in rows)]

def obd_series(transactions):
    channels={}
    # Use monotonic relative time only when complete and valid; old logs keep indices.
    times=[tx.get("elapsed_s") for tx in transactions]
    timed=bool(times) and all(type(t) in (int,float) and math.isfinite(t) and t>=0 for t in times)
    timed=timed and all(a<=b for a,b in zip(times,times[1:]))
    if any(t is not None for t in times) and not timed:
        raise ValueError("Invalid or incomplete elapsed time")
    axis="Zeit seit Sitzungsbeginn [s]" if timed else "Abfrageindex"
    for i,tx in enumerate(transactions):
        seen=set()
        for row in tx["records"]:
            if row.get("status")!="ok" or "value" not in row:continue
            k=(row["ecu"],tx["command"],row["label"],row["unit"])
            if k in seen:raise ValueError("Multiple samples of same channel in one transaction")
            seen.add(k)
            v=row["value"]
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):
                raise ValueError("Invalid sample")
            channels.setdefault(k,[]).append((i,v))
            if "sensor_trim_pct" in row:
                trim=row["sensor_trim_pct"]
                if trim is not None and (type(trim) not in (int,float) or not math.isfinite(trim)):
                    raise ValueError("Invalid sensor trim")
                trim_key=(row["ecu"],tx["command"],row["label"]+" / Gemischkorrektur","%")
                if trim_key in seen:raise ValueError("Multiple samples of same channel")
                seen.add(trim_key)
                channels.setdefault(trim_key,[]).append((i,trim))
    # Only transactions of the same requested PID are relevant. Mark missed
    # responses explicitly rather than drawing a continuous line across them.
    result=[]
    for (ecu,command,label,unit),points in channels.items():
        values=dict(points)
        timeline=tuple((times[i] if timed else i,values.get(i)) for i,tx in enumerate(transactions) if tx["command"]==command)
        result.append(Series(f"{ecu} / {label}",unit,axis,timeline))
    return result

def segments(series):
    """Split at missing measurements; never replace missing readings with zero."""
    runs=[]; run=[]
    for x,y in series.points:
        if y is None:
            if run:runs.append(tuple(run));run=[]
        else:
            if not math.isfinite(x) or not math.isfinite(y):raise ValueError("Invalid plot point")
            run.append((x,y))
    if run:runs.append(tuple(run))
    return runs

def layout(series):
    if not 1<=len(series)<=4:
        raise ValueError("Ein bis vier Messkanäle auswählen")
    if len({s.axis for s in series})!=1:
        raise ValueError("Unterschiedliche Zeitachsen nicht kombinierbar")
    runs=[segments(s) for s in series]
    xs=[x for s in series for x,_ in s.points]
    if not xs: raise ValueError("Keine Messpunkte")
    lo,hi=min(xs),max(xs)
    if not math.isfinite(hi-lo) or (hi==lo and lo+1<=lo):
        raise ValueError("Zeitachsenbreite nicht darstellbar")
    return (lo, hi if hi>lo else lo+1), runs
