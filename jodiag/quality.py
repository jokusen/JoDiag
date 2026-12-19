"""Explicit rule-based observation checks, not automatic fault diagnoses."""
import math
from .telemetry import Series

def finite(v):
    return type(v) in (float,int) and math.isfinite(v)

def inspect(series,*,lower=None,upper=None,max_step=None,flat_samples=None):
    if any(v is not None and not finite(v) for v in (lower,upper,max_step)):
        raise ValueError("Invalid rule threshold")
    if lower is not None and upper is not None and lower>upper or max_step is not None and max_step<0:
        raise ValueError("Invalid rule bounds")
    if flat_samples is not None and (type(flat_samples) is not int or flat_samples<2):
        raise ValueError("Invalid flat run length")
    observations=[];prev=None;run=0;last_x=None
    for i,(x,y) in enumerate(series.points):
        if not finite(x) or last_x is not None and x<last_x:raise ValueError("Invalid sample axis")
        last_x=x
        if y is None:
            observations.append({"index":i,"x":x,"kind":"missing"});prev=None;run=0;continue
        if not finite(y):raise ValueError("Invalid measurement")
        if lower is not None and y<lower or upper is not None and y>upper:
            observations.append({"index":i,"x":x,"kind":"outside_configured_range","value":y})
        if prev is not None and max_step is not None and abs(y-prev)>max_step:
            observations.append({"index":i,"x":x,"kind":"step_above_configured_limit","value":y})
        run=run+1 if prev is not None and y==prev else 1
        if run==flat_samples:observations.append({"index":i,"x":x,"kind":"constant_run","samples":run})
        prev=y
    return {"channel":series.label,"unit":series.unit,"axis":series.axis,
            "rules":{"lower":lower,"upper":upper,"max_step":max_step,"flat_samples":flat_samples},
            "observations":observations,"note":"Configured observation rules only; no automatic component diagnosis."}
