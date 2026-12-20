"""Reproducible, bounded synthetic exploration. No hardware or private data."""
import random,hashlib,json,argparse
from . import quality,measure_import,obd_extended,combination_lab,hypothesis_lab,dynamic_lab
from .telemetry import Series

SEEDS=tuple(range(128))
MUTATIONS=("none","wrong_pid","duplicate","truncated","foreign","pending")
REPAIRS=(("motor_trim","motor_idle_trim","motor_normal"),("motor_temp","motor_sensor_flat","motor_normal"),("ev_cell","ev_cell_drop","ev_normal"),("ev_charge","ev_charge_mismatch","ev_normal"),("rdks","rdks_pressure_loss","rdks_normal"))
def case(seed):
    if type(seed) is not int or not 0<=seed<=2**32-1:raise ValueError("Invalid seed")
    r=random.Random(seed)
    c={k:r.choice(v) for k,v in combination_lab.AXES.items()}
    # Intentionally include exact limits, immediately outside and gaps.
    values=[r.choice((None,0,1,10,11,20,21,30)) for _ in range(24)]
    return {"seed":seed,"config":c,"values":values,"mutation":r.choice(MUTATIONS)}
def stable_id(c):
    return hashlib.sha256(json.dumps(c,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def run(seed):
    c=case(seed);v=c["values"];checks={}
    def check(k,ok):checks[k]=bool(ok)
    data={"schema":"jodiag.measure.v1","kind":"simulation","source":"seeded synthetic instrument","calibration_status":"not_applicable","channels":{"signal":"V"},"samples":[{"time_s":i,"signal":x} for i,x in enumerate(v)]}
    series=measure_import.series(data)[0];summary=measure_import.analyze(data)["channels"]["signal"]
    good=[x for x in v if x is not None]
    check("sample_count",summary["observed"]==len(good) and summary["missing"]==len(v)-len(good))
    check("extrema",summary["min"]==(min(good) if good else None) and summary["max"]==(max(good) if good else None))
    actual=quality.inspect(series,lower=0,upper=20,max_step=10,flat_samples=3)["observations"]
    expected={(i,"missing") for i,x in enumerate(v) if x is None}
    expected|={(i,"outside_configured_range") for i,x in enumerate(v) if x is not None and not 0<=x<=20}
    expected|={(i,"step_above_configured_limit") for i,(a,b) in enumerate(zip(v,v[1:]),1) if a is not None and b is not None and abs(a-b)>10}
    expected|={(i,"constant_run") for i in range(2,len(v)) if v[i] is not None and v[i]==v[i-1]==v[i-2] and (i==2 or v[i-3]!=v[i])}
    check("quality_oracle",{(x["index"],x["kind"]) for x in actual}==expected and len(actual)==len(expected))
    base=combination_lab.run(c["config"]);check("combined_faults",base["passed"])
    addresses,raw=combination_lab.fixture(c["config"]);addr=addresses[0]
    def frame(a,p):return a+" "+f"{len(bytes.fromhex(p)):02X} "+p
    mutation=c["mutation"]
    if mutation=="wrong_pid":raw["0105"]=frame(addr,"41 0C 46")
    elif mutation=="duplicate":raw["0105"]+="\r"+raw["0105"].split("\r")[0]
    elif mutation=="truncated":raw["0105"]=addr+" 03 41 05"
    elif mutation=="foreign":raw["0105"]+="\r"+frame("7EF" if c["config"]["protocol"]=="6" else "18DAF17F","41 05 46")
    elif mutation=="pending":raw["0105"]=frame(addr,"7F 01 78")
    try:
        obd_extended.inventory(c["config"]["protocol"],raw.__getitem__,health=True,auto_select=True)
        accepted=True
    except ValueError:accepted=False
    check("protocol_rejection",accepted==(mutation=="none"))
    return {"scenario":f"explore_seed_{seed:08d}","kind":"simulation","hardware_access":False,"passed":all(checks.values()),"configuration":c,"configuration_sha256":stable_id(c),"checks":checks}
def repair_case(model,before,after,variant):
    a=dynamic_lab.make(before);b=dynamic_lab.make(after)
    if variant=="missing":
        # Remove a relevant outcome channel without changing the controls.
        channel={"motor_trim":"trim","motor_temp":"coolant","ev_cell":"cell_2","ev_charge":"charge_power_kw","rdks":"reference_pressure"}[model]
        b["samples"][5 if model not in ("ev_charge","rdks") else 9][channel]=None
    elif variant in ("unchanged","persists"):
        b=dynamic_lab.make(before)
        if variant=="persists":
            # A different sample set with unchanged control channels and fault pattern.
            channel={"motor_trim":"trim","motor_temp":"coolant","ev_cell":"aux_voltage_v","ev_charge":"aux_voltage_v","rdks":"reference_pressure"}[model]
            if model=="rdks":b["samples"][0][channel]+=1
            else:b["samples"][0][channel]+=0.1
    confirmed=variant!="unconfirmed"
    result=hypothesis_lab.repeat(model,a,b,conditions_confirmed=confirmed)
    expected="pattern_not_observed_in_repeat" if variant=="resolved" else "pattern_persists" if variant=="persists" else "not_comparable"
    return {"scenario":f"explore_repair_{model}_{variant}","kind":"simulation","hardware_access":False,"passed":result["status"]==expected and not result["repair_verified"],"expected":expected,"actual":result["status"],"checks":{"comparison_guard":result["status"]==expected,"no_repair_certification":not result["repair_verified"]}}
def run_all(seeds=SEEDS):
    rows=[]
    for seed in seeds:
        try:rows.append(run(seed))
        except Exception as exc:rows.append({"scenario":f"explore_seed_{seed:08d}","kind":"simulation","hardware_access":False,"passed":False,"configuration":case(seed),"configuration_sha256":stable_id(case(seed)),"error":type(exc).__name__+": "+str(exc),"checks":{}})
    for model,before,after in REPAIRS:
        for variant in ("resolved","missing","unchanged","unconfirmed","persists"):
            try:rows.append(repair_case(model,before,after,variant))
            except Exception as exc:rows.append({"scenario":f"explore_repair_{model}_{variant}","kind":"simulation","hardware_access":False,"passed":False,"error":type(exc).__name__+": "+str(exc),"checks":{}})
    return rows

def assess(rows):
    expected={f"explore_seed_{seed:08d}" for seed in SEEDS}|{f"explore_repair_{model}_{v}" for model,_,_ in REPAIRS for v in ("resolved","missing","unchanged","unconfirmed","persists")}
    seen=set();duplicates=[];failures=[];mutations=set();invalid=[]
    for r in rows:
        ident=r["scenario"]
        if ident in seen:duplicates.append(ident)
        seen.add(ident)
        if "configuration" in r:
            c=r["configuration"];mutations.add(c["mutation"])
            if c!=case(c["seed"]) or ident!=f"explore_seed_{c['seed']:08d}" or r.get("configuration_sha256")!=stable_id(c):invalid.append(ident)
        if not r["passed"]:
            failed=sorted(k for k,v in r.get("checks",{}).items() if not v)
            priority=0 if any(k in ("protocol_rejection","no_repair_certification","comparison_guard") for k in failed) else 1 if r.get("error") or "combined_faults" in failed else 2
            failures.append({"scenario":ident,"priority":priority,"failed_checks":failed,"reproduce_seed":r.get("configuration",{}).get("seed"),"error":r.get("error")})
    return {"expected":len(expected),"executed":len(seen),"missing":sorted(expected-seen),"unexpected":sorted(seen-expected),"duplicates":duplicates,"invalid":invalid,"missing_mutations":sorted(set(MUTATIONS)-mutations),"failures":sorted(failures,key=lambda r:(r["priority"],r["scenario"])),"scope":"seed corpus and explicit synthetic repair cases only"}

def discover(start,count,known=()):
    """Bounded new signal/transport cases outside the permanent baseline corpus."""
    if type(start) is not int or type(count) is not int or not 128<=start<=2**32-1 or not 1<=count<=256 or start+count>2**32:
        raise ValueError("Select 1–256 seeds outside the fixed corpus")
    signatures={stable_id({k:v for k,v in case(i).items() if k!="seed"}) for i in SEEDS}
    signatures.update(known)
    rows=[];skipped=0
    for seed in range(start,start+count):
        c=case(seed);sig=stable_id({k:v for k,v in c.items() if k!="seed"})
        if sig in signatures:skipped+=1;continue
        signatures.add(sig)
        try:rows.append(run(seed))
        except Exception as exc:rows.append({"scenario":f"explore_seed_{seed:08d}","kind":"simulation","hardware_access":False,"passed":False,"configuration":c,"configuration_sha256":stable_id(c),"error":type(exc).__name__+": "+str(exc),"checks":{}})
    failures=assess(rows)["failures"]
    return {"schema":"jodiag.exploration.v1","kind":"simulation","start_seed":start,"requested":count,"novel_cases":len(rows),"skipped_duplicates":skipped,"passed":sum(r["passed"] for r in rows),"failures":failures,"cases":rows,"hardware_access":False}

def main():
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--start",type=int,default=128);p.add_argument("--count",type=int,default=128);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();r=discover(a.start,a.count)
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in r.items() if k!="cases"},ensure_ascii=False))
    return 0 if r["novel_cases"]>0 and not r["failures"] else 1
if __name__=="__main__":raise SystemExit(main())
