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
    # Only transactions of the same requested PID are relevant. Mark missed
    # responses explicitly rather than drawing a continuous line across them.
    result=[]
    for (ecu,command,label,unit),points in channels.items():
        values=dict(points)
        timeline=tuple((i,values.get(i)) for i,tx in enumerate(transactions) if tx["command"]==command)
        result.append(Series(f"{ecu} / {label}",unit,"Abfrageindex",timeline))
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
