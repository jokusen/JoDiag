"""Synthetic multi-ECU workshop with independent virtual instrument.

Values and fault models are test fixtures, not OEM specifications.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from . import obd_extended,obd_status_lab,obd_workbench,simulator,workshop,workshop_flow,workshop_flow_lab,hypothesis_lab,measure_import,dynamic_lab

SCENARIOS=("healthy","shared_supply","signal_bias","intake_pattern","mechanical_ambiguity","missing_ecu","missing_reference","conflicting_reference","foreign_response","disconnect")

def frame(addr,payload):
    return addr+" "+f"{len(bytes.fromhex(payload)):02X} "+payload

def fixture(name):
    if name not in SCENARIOS:raise ValueError("Unknown network scenario")
    r=obd_status_lab.fixture("6")
    # Two synthetic OBD responders, independently advertised PID sets.
    r["0100"]=frame("7E8","41 00 08 11 00 00")+"\r"+frame("7E9","41 00 08 10 00 00")
    engine="43 00";other="43 00"
    if name=="shared_supply":engine=other="43 01 05 62"
    if name in ("signal_bias","missing_reference","conflicting_reference"):engine="43 01 01 18"
    if name in ("intake_pattern","mechanical_ambiguity"):engine="43 01 01 71"
    r["03"]=frame("7E8",engine)+(("\r"+frame("7E9",other)) if name!="missing_ecu" else "")
    r["07"]=frame("7E8","47 00")+"\r"+frame("7E9","47 00")
    r["0A"]=frame("7E8","4A 00")+"\r"+frame("7E9","4A 00")
    r["0105"]=frame("7E8","41 05 46")+"\r"+frame("7E9","41 05 46")
    r["010C"]=frame("7E8","41 0C 0C 80")+"\r"+frame("7E9","41 0C 0C 80")
    r["0110"]=frame("7E8","41 10 01 F4")
    if name=="foreign_response":r["03"]+= "\r"+frame("7EA","43 00")
    if name=="disconnect":r["03"]=None
    return r

def instrument(name):
    if name not in SCENARIOS:raise ValueError("Unknown instrument scenario")
    return measure_import.validate({"schema":"jodiag.measure.v1","kind":"simulation","source":"Virtual JoMeasure; synthetic relative measurement clock","calibration_status":"not_applicable",
      "channels":{"supply_ecu_a":"V","supply_ecu_b":"V","independent_temp":"°C","reference_signal":"V"},
      "samples":[{"time_s":i*2,"supply_ecu_a":10.2 if name=="shared_supply" and i>=2 else 13.8,
          "supply_ecu_b":10.3 if name=="shared_supply" and i>=2 else 13.8,
          "independent_temp":None if name=="missing_reference" else 85 if name in ("signal_bias","conflicting_reference") else 30,
          "reference_signal":0.95 if name=="intake_pattern" else None if name=="mechanical_ambiguity" else 1.0} for i in range(6)]})

def run(name):
    t=simulator.SimTransport(fixture(name))
    with TemporaryDirectory(prefix="jodiag-network-") as directory:
        root=Path(directory);p=root/"sim.jsonl"
        try:
            r=obd_extended.capture("SIM",0,p,"6",confirmed=True,health=True,auto_select=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
        except (ValueError,OSError) as exc:
            if name not in ("foreign_response","disconnect"):raise
            expected="ValueError" if name=="foreign_response" else "OSError"
            return {"scenario":"network_"+name,"kind":"simulation","hardware_access":False,"passed":type(exc).__name__==expected and t.closed and t.commands[-1]=="ATPC","expected":expected,"actual":type(exc).__name__}
        if name in ("foreign_response","disconnect"):
            return {"scenario":"network_"+name,"kind":"simulation","hardware_access":False,"passed":False,"actual":"unexpected acceptance"}
        report=obd_workbench.overview(r,obd_extended.NUMERIC)
        m=instrument(name);mp=root/"measure.json";mp.write_text(json.dumps(m))
        case=workshop.create(workshop_flow_lab.VEHICLE,"Synthetic network",["electrical"])
        case=workshop.attach_measurement(case,mp,"Synthetic independent instrument",confirmed=True)
        flow=workshop_flow.build(workshop_flow_lab.VEHICLE,case,root,measurement_paths=[mp],confirmed=True)
        faults={e["address"]:e["faults"]["confirmed"] for e in report["ecus"]}
        expected={"shared_supply":["P0562"],"signal_bias":["P0118"],"missing_reference":["P0118"],"conflicting_reference":["P0118"],"intake_pattern":["P0171"],"mechanical_ambiguity":["P0171"]}.get(name,[])
        actual=faults["7E8"]["codes"]
        other=faults["7E9"]["codes"]
        conditions=[actual==expected,other==(["P0562"] if name=="shared_supply" else None if name=="missing_ecu" else []),t.closed,t.commands[-1]=="ATPC",
             flow["evidence"][0]["linked_to_case"],any(s["kind"]=="simulation" for s in flow["next_steps"]),not flow["repair_verified"]]
        instrument_summary=measure_import.analyze(m)
        if name=="shared_supply":
            conditions.append(all(instrument_summary["channels"][k]["min"]<11 for k in ("supply_ecu_a","supply_ecu_b")))
        hypotheses=None
        if name in ("signal_bias","missing_reference","conflicting_reference"):
            ecu_temp=next(v["mean"] for e in report["ecus"] if e["address"]=="7E8" for v in e["measurements"] if v["command"]=="0105")
            ref=instrument_summary["channels"]["independent_temp"]["min"]
            outcome="unknown" if ref is None else "disagreement" if abs(ref-ecu_temp)>15 else "agreement"
            obs=[hypothesis_lab.evidence("temperature_pair",outcome,"decoded ECU and virtual instrument")]
            if name=="signal_bias":obs+=[hypothesis_lab.evidence("signal_reference","abnormal","independent synthetic reference")]
            if name=="conflicting_reference":obs+=[hypothesis_lab.evidence("temperature_pair","agreement","contradictory fixture")]
            hypotheses=hypothesis_lab.review("motor_temp",obs)
            conditions.append(hypotheses["status"]=="conflicting_evidence" if name=="conflicting_reference" else any(h["id"]=="sensor" and h["state"]==("unresolved" if name=="missing_reference" else "consistent_with_model") for h in hypotheses["hypotheses"]))
        if name in ("intake_pattern","mechanical_ambiguity"):
            patterns=dynamic_lab.analyze(dynamic_lab.make("motor_idle_trim"))["findings"]
            trim="idle_high" if any(f["code"]=="idle_trim_pattern" for f in patterns) else "unknown"
            # Invented independent test result, not a physical voltage-to-leak rule.
            ref=instrument_summary["channels"]["reference_signal"]["min"]
            obs=[hypothesis_lab.evidence("trim_profile",trim,"synthetic profile"),hypothesis_lab.evidence("intake_integrity","unknown" if ref is None else "abnormal" if ref==0.95 else "normal","invented independent test fixture")]
            hypotheses=hypothesis_lab.review("motor_trim",obs)
            conditions.append(any(h["id"]=="other" and h["state"]=="unresolved" for h in hypotheses["hypotheses"]))
        return {"scenario":"network_"+name,"kind":"simulation","hardware_access":False,"passed":all(conditions),
            "faults":faults,"instrument":instrument_summary,"hypotheses":hypotheses,"repair_verified":False,
            "series":[{"label":s.label,"unit":s.unit,"axis":s.axis,"points":[list(x) for x in s.points]} for s in measure_import.series(m)]}

def run_all():return [run(n) for n in SCENARIOS]
