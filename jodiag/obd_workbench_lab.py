"""Simulated automatic measurement recommendation across six fixed protocols."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import obd_extended as e,obd_status_lab as lab,obd_workbench as work
from .kwp_lab import frame
from .simulator import SimTransport

def run_all():
    rows=[]
    with TemporaryDirectory() as d:
        for proto in "456789":
            q="7E8" if proto in "68" else "18DAF110"
            temp=frame("41 05 50",ecu=0x7a) if proto in "45" else q+" 03 41 05 50"
            rpm=frame("41 0C 0C 80",ecu=0x7a) if proto in "45" else q+" 04 41 0C 0C 80"
            t=SimTransport({**lab.fixture(proto),"0105":temp,"010C":rpm})
            r=e.capture("SIM",0,Path(d)/(proto+".jsonl"),proto,confirmed=True,health=True,auto_select=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            w=work.overview(r,e.NUMERIC);p=w["measurement_plan"]["selected"]
            valid=bool(p) and len(p)<=8 and all("01"+x in t.commands for x in p) and w["ecus"][0]["faults"]["confirmed"]["codes"]==["P0171"] and not w["repair_verified"] and t.closed
            rows.append({"scenario":"obd_workbench_"+proto,"kind":"simulation","hardware_access":False,"passed":valid})
    return rows
