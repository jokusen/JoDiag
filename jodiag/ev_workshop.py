"""Offline battery trends and charge evidence; no OEM limits or HV clearance."""
from collections import Counter
import math
from . import ev

def analyze(data,*,max_gap_s=30):
    ev.validate(data)
    if type(max_gap_s) not in (int,float) or not math.isfinite(max_gap_s) or not 0<max_gap_s<=3600:raise ValueError("Explicit integration gap limit required")
    rows=data["samples"];count=data.get("expected_cells")
    cell_rows=[];complete=[];lowest=Counter();highest=Counter()
    for r in rows:
        c=ev.cell_stats(r,count)
        cell_rows.append({"time_s":r["time_s"],**c})
        if c["complete"] and c["delta_mv"] is not None:
            complete.append(c)
            for k,v in r["cells_v"].items():
                if v==c["lowest_v"]:lowest[k]+=1
                if v==c["highest_v"]:highest[k]+=1
    # Positive/negative energy separately, only where both endpoints have power
    # and sign is known. Split intervals that cross zero.
    sign=data["power_sign"];charge=discharge=covered=0.;gaps=0
    for a,b in zip(rows,rows[1:]):
        dt=b["time_s"]-a["time_s"];x=a.get("charge_power_kw");y=b.get("charge_power_kw")
        if not dt:continue
        if dt>max_gap_s or x is None or y is None or sign=="unknown":gaps+=1;continue
        if sign=="positive_discharge":x,y=-x,-y
        covered+=dt
        if x*y<0:
            fraction=abs(x)/(abs(x)+abs(y))
            pieces=((x,0,dt*fraction),(0,y,dt*(1-fraction)))
        else:pieces=((x,y,dt),)
        for u,v,t in pieces:
            energy=(u+v)*t/7200
            if energy>=0:charge+=energy
            else:discharge-=energy
    total=rows[-1]["time_s"]-rows[0]["time_s"]
    modules=[]
    for r in rows:
        m={k:v for k,v in r.get("modules_c",{}).items() if v is not None}
        if m:modules.append({"time_s":r["time_s"],"observed_modules":len(m),"min_c":min(m.values()),"max_c":max(m.values()),"delta_c":max(m.values())-min(m.values())})
    return {"schema":"jodiag.ev_workshop.v1","kind":data["kind"],"vehicle_variant":data["vehicle_variant"],"source":data["source"],
            "samples":len(rows),"cell_snapshots":cell_rows,"complete_cell_snapshots":len(complete),"max_complete_delta_mv":max((c["delta_mv"] for c in complete),default=None),
            "lowest_cell_appearances":dict(lowest),"highest_cell_appearances":dict(highest),"module_temperature_snapshots":modules,
            "energy":{"sign":sign,"charge_kwh":charge if covered else None,"discharge_kwh":discharge if covered else None,"covered_seconds":covered,"duration_seconds":total,"skipped_intervals":gaps,"max_gap_s":max_gap_s,"estimate_only":True},
            "battery_health_verified":False,"hv_safe_verified":False,"vehicle_requests_sent":0,
            "note":"Nur dokumentierte Beobachtungen. Zellspreizung nur für vollständige Zelllisten; Energie aus zeitlich begrenzter Leistungsintegration, kein Kapazitäts- oder SOH-Nachweis."}
