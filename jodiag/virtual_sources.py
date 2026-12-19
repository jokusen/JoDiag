"""Synthetic EV and JoRDKS regression fixtures; never claim real measurements."""
from . import ev,rdks_archive
from .quality import inspect

def run_ev():
    data={"schema":"jodiag.ev.v1","kind":"simulation","source":"Virtual EV; synthetic",
          "vehicle_variant":"demo, not OEM-specific","current_sign":"positive_charge",
          "power_sign":"positive_charge","expected_cells":3,
          "samples":[{"time_s":0,"soc_user_pct":40,"cells_v":{"1":3.70,"2":3.71,"3":3.72}},
                     {"time_s":5,"soc_user_pct":41,"cells_v":{"1":3.71,"2":3.72}},
                     {"time_s":10,"soc_user_pct":42,"cells_v":{"1":3.72,"2":3.73,"3":3.80}}]}
    rows=ev.analyze(data)["cell_snapshots"]
    s=next(x for x in ev.series(data) if x.unit=="mV")
    checks=inspect(s,upper=50)
    ok=([r["complete"] for r in rows]==[True,False,True] and [v for _,v in s.points]==[20,None,80]
        and [r["kind"] for r in checks["observations"]]==["missing","outside_configured_range"])
    return {"scenario":"ev_cell_observations","kind":"simulation","hardware_access":False,"passed":ok,
            "expected":"partial data and configured range flagged","actual":checks,
            "series":[{"label":s.label,"unit":s.unit,"axis":"Simulierte Zeit [s]","points":[list(p) for p in s.points]}]}

def run_rdks():
    data=[{"observed_at":f"2026-01-01T00:00:0{i}+00:00","kind":k,"data":d} for i,(k,d) in enumerate([
        ("status_snapshot",{"rx_decoded_total":10,"uptime_seconds":20}),
        ("collector_warning",{"error":"TimeoutError: timed out"}),
        ("status_snapshot",{"rx_decoded_total":1,"uptime_seconds":1}),
        ("collector_warning",{"error":"URLError: No route to host"})])]
    result,statuses=rdks_archive.analyze(data)
    s=next(x for x in rdks_archive.series(statuses) if x.label=="rx_decoded_total")
    ok=(result["collector_warning_categories"]=={"timeout":1,"no_route":1} and result["uptime_decreases"]==1
        and not result["sensors"] and any(v is None for _,v in s.points))
    return {"scenario":"rdks_collector_reset","kind":"simulation","hardware_access":False,"passed":ok,
            "expected":"timeout, route error and counter reset; no sensor assignment","actual":result,
            "series":[{"label":s.label,"unit":s.unit,"axis":"Simulierter Archivindex","points":[list(p) for p in s.points]}]}
def run_all():return [run_ev(),run_rdks()]
