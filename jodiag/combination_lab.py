"""Deterministic cross-domain synthetic matrix, no hardware or private data."""
from itertools import product,combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json
from . import obd_extended,obd_workbench,measure_import,hypothesis_lab,rdks_history

AXES={"protocol":("6","7"),"responders":(2,3),"supply":("normal","low"),
      "temperature":("normal","biased"),"communication":("ok","missing","negative"),
      "reference":("available","missing","conflicting"),"speed":("idle","raised"),"rf":("received","gap")}
def configs():
    return [dict(zip(AXES,values)) for values in product(*AXES.values())]

def validate(config):
    if not isinstance(config,dict) or set(config)!=set(AXES) or any(type(config[k]) not in {type(x) for x in v} or config[k] not in v for k,v in AXES.items()):
        raise ValueError("Invalid synthetic configuration")
    return config

def key(c):
    return "matrix_"+hashlib.sha256(json.dumps(validate(c),sort_keys=True).encode()).hexdigest()[:20]

def fixture(c):
    validate(c)
    addresses=[f"7E{8+i:X}" if c["protocol"]=="6" else f"18DAF1{16+i:02X}" for i in range(c["responders"])]
    def f(a,p):return a+" "+f"{len(bytes.fromhex(p)):02X} "+p
    def all_(p):return "\r".join(f(a,p) for a in addresses)
    raw={"0100":all_("41 00 08 10 00 00"),"07":all_("47 00"),"0A":all_("4A 00"),
         "0105":all_("41 05 46" if c["temperature"]=="biased" else "41 05 7D"),
         "010C":all_("41 0C 0C 80" if c["speed"]=="idle" else "41 0C 22 60")}
    frames=[]
    for i,a in enumerate(addresses):
        codes=[]
        if c["supply"]=="low":codes.append("05 62")
        if i==0 and c["temperature"]=="biased":codes.append("01 18")
        if i==len(addresses)-1 and c["communication"]!="ok":
            if c["communication"]=="negative":frames.append(f(a,"7F 03 11"))
            continue
        frames.append(f(a,f"43 {len(codes):02X}"+(" "+" ".join(codes) if codes else "")))
    raw["03"]="\r".join(frames)
    return addresses,raw

def measure(c):
    return measure_import.validate({"schema":"jodiag.measure.v1","kind":"simulation","source":"matrix virtual instrument","calibration_status":"not_applicable",
       "channels":{"supply":"V","temperature":"°C"},"samples":[{"time_s":i*2,"supply":10.2 if c["supply"]=="low" else 13.8,
          "temperature":None if c["reference"]=="missing" else 85} for i in range(3)]})

def rf_history(c):
    # Synthetic archive lives only in a temporary directory, never in the private corpus.
    sample={"model":"Renault-0435R","id":"ABCDEF","pressure_kPa":220,"temperature_C":20,"rssi":-50}
    rows=[{"kind":"rx_snapshot","observed_at":f"2026-01-01T00:00:0{i}+00:00","data":{"receiver":{"tpms_messages":[sample] if c["rf"]=="received" else []}}} for i in range(2)]
    with TemporaryDirectory() as d:
        p=Path(d)/"simulation.jsonl";p.write_text("\n".join(json.dumps(r) for r in rows),encoding="utf-8")
        h=rdks_history.history([p,p])
    return {"sensor_count":len(h["sensors"]),"appearances":sum(s["ring_appearances"] for s in h["sensors"]),"source_count":len(h["source_hashes"]),
            "errors":len(h["errors"]),"wheel_assignment_verified":h["wheel_assignment_verified"],"unique_rf_transmissions_verified":h["unique_rf_transmissions_verified"]}

def run(c):
    validate(c);addresses,raw=fixture(c)
    r=obd_extended.inventory(c["protocol"],raw.__getitem__,health=True,auto_select=True)
    view=obd_workbench.overview(r,obd_extended.NUMERIC)
    checks={}
    def check(n,v):checks[n]=bool(v)
    check("responder_inventory",[e["address"] for e in view["ecus"]]==addresses)
    for i,e in enumerate(view["ecus"]):
        expected=(["P0562"] if c["supply"]=="low" else [])+(["P0118"] if i==0 and c["temperature"]=="biased" else [])
        fault=e["faults"]["confirmed"]
        missing=i==len(addresses)-1 and c["communication"]!="ok"
        check("fault_scope_"+str(i),fault["codes"] is None and fault["status"]==("not_observed" if c["communication"]=="missing" else "negative_response") if missing else fault["status"]=="ok" and sorted(fault["codes"])==sorted(expected))
        check("other_categories_"+str(i),all(e["faults"][k]["codes"]==[] for k in ("pending","permanent")))
    check("measurement_bound",len(view["measurement_plan"]["selected"])<=8 and set(view["measurement_plan"]["selected"])=={"05","0C"})
    values=view["ecus"][0]["measurements"]
    temp=next(v["mean"] for v in values if v["command"]=="0105")
    rpm=next(v["mean"] for v in values if v["command"]=="010C")
    check("rpm_decode",rpm==(800 if c["speed"]=="idle" else 2200))
    check("temperature_decode",temp==(30 if c["temperature"]=="biased" else 85))
    m=measure_import.analyze(measure(c));ref=m["channels"]["temperature"]["min"]
    check("instrument_supply",m["channels"]["supply"]["min"]==(10.2 if c["supply"]=="low" else 13.8))
    outcome="unknown" if ref is None else "disagreement" if abs(ref-temp)>15 else "agreement"
    obs=[hypothesis_lab.evidence("temperature_pair",outcome,"synthetic decoded and independent measurements")]
    if c["reference"]=="conflicting":obs.append(hypothesis_lab.evidence("temperature_pair","agreement" if outcome=="disagreement" else "disagreement","contradictory synthetic reference"))
    h=hypothesis_lab.review("motor_temp",obs)
    if c["reference"]=="conflicting":check("hypothesis_conflict",h["status"]=="conflicting_evidence" and not h["hypotheses"])
    else:
        states={x["id"]:x["state"] for x in h["hypotheses"]}
        expected="unresolved" if c["reference"]=="missing" else "consistent_with_model" if c["temperature"]=="biased" else "inconsistent_with_model"
        check("hypothesis_discrimination",states["sensor"]==expected and states["other"]=="unresolved")
    rf=rf_history(c);received=c["rf"]=="received"
    check("rf_history",rf["sensor_count"]==int(received) and rf["appearances"]==2*int(received) and rf["source_count"]==1 and rf["errors"]==0 and not rf["wheel_assignment_verified"] and not rf["unique_rf_transmissions_verified"])
    check("no_repair_verdict",not view["repair_verified"] and not h["repair_verified"] and not view["whole_vehicle_verified"])
    return {"scenario":key(c),"kind":"simulation","hardware_access":False,"config":dict(c),"passed":all(checks.values()),"checks":checks}

def run_all():
    rows=[]
    for c in configs():
        try:rows.append(run(c))
        except Exception as exc:rows.append({"scenario":key(c),"kind":"simulation","hardware_access":False,"config":c,"passed":False,"error":type(exc).__name__+": "+str(exc),"checks":{}})
    return rows

def coverage(rows):
    expected={key(c) for c in configs()};observed=set();passed=set();duplicates=[];invalid=[]
    pair_expected={(a,x,b,y) for a,b in combinations(AXES,2) for x in AXES[a] for y in AXES[b]}
    pairs=set();successful_pairs=set()
    for r in rows:
        try:
            c=validate(r["config"]);k=key(c)
            if r["scenario"]!=k or type(r["passed"]) is not bool:raise ValueError("Invalid result")
        except (ValueError,TypeError,KeyError):invalid.append("invalid row");continue
        if k in observed:duplicates.append(k)
        observed.add(k)
        p={(a,c[a],b,c[b]) for a,b in combinations(AXES,2)};pairs.update(p)
        if r["passed"]:passed.add(k);successful_pairs.update(p)
    return {"expected":len(expected),"executed":len(observed),"passed":len(passed),"missing":sorted(expected-observed),
            "failed":sorted(observed-passed),"duplicates":duplicates,"invalid":invalid,"pair_expected":len(pair_expected),
            "pair_executed":len(pairs),"pair_passed":len(successful_pairs),"missing_pairs":[list(p) for p in sorted(pair_expected-pairs,key=repr)],
            "scope":"synthetic configured matrix only; not source-code or real-vehicle coverage"}
