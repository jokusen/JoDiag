"""Synthetic emissions-status scenarios; never recorded vehicle evidence."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import obd_extended as e,obd_extended_lab as lab
from .kwp_lab import frame
from .simulator import SimTransport

def fixture(protocol):
    q="7E8" if protocol in ("6","8") else "18DAF110"
    kwp=protocol in ("4","5")
    def wrap(p):
        return frame(p,ecu=0x7a) if kwp else q+" "+f"{len(bytes.fromhex(p)):02X} "+p
    return {**lab.fixture(protocol),"0100":wrap("41 00 88 11 00 01"),"0140":wrap("41 40 84 00 00 00"),
            "03":wrap("43 01 71 00 00 00 00" if kwp else "43 01 01 71"),
            "07":wrap("47 03 01 00 00 00 00" if kwp else "47 01 03 01"),
            "0A":wrap("4A 01 01 71"),"0101":wrap("41 01 81 17 21 20"),"0141":wrap("41 41 00 15 01 20")}

def run_all():
    out=[]
    with TemporaryDirectory() as d:
        for proto in "456789":
            t=SimTransport(fixture(proto))
            r=e.capture("SIM",0,Path(d)/(proto+".jsonl"),proto,confirmed=True,health=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            rows=next(iter(r["emissions_status"].values()))
            passed=(r["status"]=="ok" and rows["03"]["codes"]==["P0171"] and rows["07"]["codes"]==["P0301"]
                    and rows["0A"]["status"]==("not_applicable_protocol" if proto in "45" else "ok")
                    and rows["0101"]["mil"] and rows["0141"]["baseline_matched"]
                    and rows["0141"]["monitors"][0]["status"]=="incomplete" and t.closed and t.commands[-1]=="ATPC")
            out.append({"scenario":"obd_status_"+proto,"kind":"simulation","hardware_access":False,"passed":passed})
    return out
