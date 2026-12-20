"""Regression cases for the new standard read runner, in-memory only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import unified_live as u, fault_reasoning
from .simulator import SimTransport
from .kwp_lab import frame

def replies(proto):
    a={**{c:"OK" for c in u.setup(proto)+("ATPC",)},"ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.5V","ATDPN":proto}
    if proto in ("4","5"):
        a.update({"0100":frame("41 00 08 18 00 00"),"010C":frame("41 0C 0C 80"),"03":frame("43 01 33")})
    else:
        ident="7E8" if proto in ("6","8") else "18DAF110"
        a.update({"0100":ident+" 06 41 00 08 18 00 00","010C":ident+" 04 41 0C 0C 80","03":ident+" 04 43 01 01 33"})
    return a

def run_all():
    cases=[(p,{}, "ok") for p in "456789"]+[
        ("6",{"ATRV":"11.0V"},"voltage_unconfirmed"),
        ("7",{"ATDPN":"A7"},"protocol_mismatch"),
        ("8",{"0100":"NO DATA"},"NO DATA"),
        ("9",{"010C":"18DAF111 04 41 0C 0C 80"},"unexpected_source")]
    out=[]
    with TemporaryDirectory() as td:
        for i,(p,override,expected) in enumerate(cases):
            t=SimTransport({**replies(p),**override})
            r=u.capture("SIM",0,Path(td)/(str(i)+".jsonl"),p,("010C",),confirmed=True,read_dtc=True,
                        factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            valid=r==expected and t.closed and t.commands[-1]=="ATPC"
            if expected in ("voltage_unconfirmed","protocol_mismatch"):valid=valid and "0100" not in t.commands
            if expected=="NO DATA":valid=valid and "010C" not in t.commands and "03" not in t.commands
            out.append({"scenario":"unified_"+p+"_"+expected,"kind":"simulation","hardware_access":False,
                        "passed":bool(valid),"actual":r,"expected":expected})
    finding=fault_reasoning.review([{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0171"]}]}])["findings"][0]
    name=finding["candidate_causes"][0]["name"]
    checks=[{"candidate":name,"outcome":x,"source_sha256":str(i)*64,"conditions":"synthetic","note":"synthetic"} for i,x in enumerate(("supports","contradicts"),1)]
    a=fault_reasoning.assess(finding,checks)
    out.append({"scenario":"unified_cause_conflict","kind":"simulation","hardware_access":False,
                "passed":a["candidates"][0]["state"]=="conflicting_manual_evidence" and not a["fault_cause_verified"]})
    return out
