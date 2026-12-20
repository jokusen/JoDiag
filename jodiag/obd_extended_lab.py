"""Reproducible multi-ECU OBD bitmap and freeze-frame fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import obd_extended as e
from .unified_lab import replies
from .kwp_lab import frame
from .simulator import SimTransport

def fixture(protocol):
    q="7E8" if protocol in ("6","8") else "18DAF110"
    def wrap(p):
        return frame(p,ecu=0x7a) if protocol in ("4","5") else q+" "+f"{len(bytes.fromhex(p)):02X} "+p
    return {**replies(protocol),"0100":wrap("41 00 08 11 00 01"),"0120":wrap("41 20 00 02 00 01"),
        "0140":wrap("41 40 04 00 00 00"),"0110":wrap("41 10 01 F4"),"012F":wrap("41 2F 80"),
        "0146":wrap("41 46 3C"),"020000":wrap("42 00 00 48 10 00 00"),
        "020200":wrap("42 02 00 01 71"),"021000":wrap("42 10 00 00 C8")}

def run_all():
    out=[]
    with TemporaryDirectory() as td:
        for i,p in enumerate("456789"):
            t=SimTransport(fixture(p))
            r=e.capture("SIM",0,Path(td)/(str(i)+".jsonl"),p,freeze=True,selected=(0x10,0x2F,0x46),confirmed=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            valid=r["status"]=="ok" and len(r["ecus"])==1 and r["ecus"][0]["freeze_dtc"]=="P0171" and t.closed and t.commands[-1]=="ATPC" and "0160" not in t.commands and "022000" not in t.commands
            out.append({"scenario":"obd_extended_"+p,"kind":"simulation","hardware_access":False,"passed":valid})
    return out
