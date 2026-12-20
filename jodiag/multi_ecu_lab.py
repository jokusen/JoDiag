"""Virtual shared K-line with isolated sessions, deterministic synthetic ECUs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import renault_reads,renault_read_lab,identity_lab,kwp_live
from .kwp_lab import frame
from .simulator import SimTransport

class Bus:
    def __init__(self,mode):
        self.mode=mode;self.active=None;self.opened=[];self.closed=[]
    def factory(self,expected):
        def open_transport(*args):
            if self.active is not None:raise AssertionError("Previous session still active")
            self.active=expected;self.opened.append(expected)
            ecu=int(expected,16)
            responses={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+expected+"F1","ATFI","ATPC")}
            responses.update({"ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.5V","ATDPN":"5"})
            responses["2180"]=frame(identity_lab.payload(),ecu=ecu)
            responses["21A0"]=frame("61 A0 04 00 08" if expected=="7A" else "61 A0 08 00 08",ecu=ecu)
            if expected=="6E" and self.mode=="wrong_source":responses["21A0"]=frame("61 A0 08 00 08",ecu=0x7a)
            if expected=="6E" and self.mode=="missing":responses["ATFI"]="BUS INIT: ERROR"
            bus=self
            class Transport(SimTransport):
                def __exit__(self,*args):
                    result=super().__exit__(*args)
                    bus.active=None;bus.closed.append(expected)
                    return result
            return Transport(responses)
        return open_transport

def run(name):
    if name not in ("normal","wrong_source","missing","revision_mismatch"):raise ValueError("Unknown scenario")
    bus=Bus(name);results=[]
    with TemporaryDirectory() as d:
        for target in ("7A","6E"):
            xml=renault_read_lab.XML.replace('Address="122"',f'Address="{int(target,16)}"')
            if target=="6E" and name=="revision_mismatch":xml=xml.replace('Version="7308"','Version="7309"')
            p=Path(d)/(target+".xml");p.write_text(xml)
            raw=frame(identity_lab.payload(),ecu=int(target,16))
            try:r=renault_reads.capture("SIM",0,p.with_suffix(".jsonl"),p,None,"x65",target,raw,["61A0"],confirmed=True,
                                       factory=bus.factory(target),delay=lambda _:None,kind="simulation")
            except ValueError:r="ValueError"
            results.append(r)
    expected=["ok",{"normal":"ok","wrong_source":"ValueError","missing":"init_not_confirmed","revision_mismatch":"identity_mismatch"}[name]]
    return {"scenario":"multi_ecu_"+name,"kind":"simulation","hardware_access":False,"passed":results==expected and bus.active is None and bus.opened==bus.closed,
            "actual":results,"expected":expected,"opened":bus.opened,"closed":bus.closed}

def run_all():return [run(n) for n in ("normal","wrong_source","missing","revision_mismatch")]
