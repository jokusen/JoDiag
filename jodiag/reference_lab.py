"""Deterministic synthetic reference-condition and sample quality scenarios."""
from copy import deepcopy
from .reference_profiles import evaluate
from .obd_replay import decode
from .kwp_lab import frame

def fixture():
    scope={"project":"synthetic","address":"7A","DiagVersion":"1","Supplier":"ABC","Soft":"0001","Version":"0002","protocol":"kwp_fast"}
    p={"schema":"jodiag.reference.v1","kind":"simulation","scope":scope,"source":"Synthetic test fixture; not vehicle limits",
       "conditions_note":"Synthetic warm stationary state","conditions":{"rpm":[700,900],"coolant_c":[80,95],"normal_closed_loop":True},
       "rules":[{"channel":"O2-Sensorsignal 1","unit":"V","lower":.1,"upper":.9,"min_samples":3,"max_gap_s":2}]}
    rows=[]
    for i in range(3):
        for pid,data in (("0C","0C 80"),("05","7D"),("03","02 00"),("14",("28","A0","28")[i]+" 80")):
            rows.append({"command":"01"+pid,"protocol":"kwp_fast","target":"7A","elapsed_s":i+len(rows)%4*.1,
                         "records":decode("01"+pid,frame("41 "+pid+" "+data,ecu=0x7a))})
    return rows,p,scope

def run(name):
    rows,p,scope=fixture();expected="not_evaluable";confirmed=True
    if name=="normal":expected="within_reference"
    elif name=="outside":
        rows[-1]["records"]=decode("0114",frame("41 14 FF 80",ecu=0x7a));expected="outside_reference"
    elif name=="cold":
        for t in rows:
            if t["command"]=="0105":t["records"]=decode("0105",frame("41 05 50",ecu=0x7a))
    elif name=="open_loop":
        for t in rows:
            if t["command"]=="0103":t["records"]=decode("0103",frame("41 03 01 00",ecu=0x7a))
    elif name=="missing":rows[-1]["records"]=[{"status":"NO DATA"}]
    elif name=="slow":
        for t in rows:t["elapsed_s"]*=10
    elif name=="unconfirmed":confirmed=False
    elif name=="wrong_target":rows[-1]["target"]="6E"
    else:raise ValueError("Unknown scenario")
    r=evaluate(rows,p,scope,kind="simulation",conditions_confirmed=confirmed)
    actual=r["findings"][0]["status"]
    return {"scenario":"reference_"+name,"kind":"simulation","hardware_access":False,"passed":actual==expected and not r["repair_verified"],
            "expected":expected,"actual":actual,"reasons":r["findings"][0]["reasons"]}

def run_all():
    return [run(n) for n in ("normal","outside","cold","open_loop","missing","slow","unconfirmed","wrong_target")]
