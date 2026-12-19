"""Synchronized synthetic vehicle signals and evidence-based review.

All thresholds, times and physical values are test fixtures, not OEM
specifications. Only explicitly synthetic data are accepted. No I/O.
"""
from . import ev,quality,rdks

AXIS="Simulierte Zeit [s]"
SCENARIOS={
    "motor_normal":("motor",set()),
    "motor_idle_trim":("motor",{"idle_trim_pattern"}),
    "motor_common_trim":("motor",{"common_trim_pattern"}),
    "motor_sensor_flat":("motor",{"temperature_disagreement"}),
    "motor_missing":("motor",{"insufficient_evidence"}),
    "ev_normal":("ev",set()),
    "ev_cell_drop":("ev",{"load_related_cell_spread"}),
    "ev_charge_limit":("ev",{"temperature_and_charge_limit"}),
    "ev_charge_mismatch":("ev",{"charge_power_disagreement"}),
    "ev_missing_cells":("ev",{"insufficient_evidence"}),
    "rdks_normal":("rdks",set()),
    "rdks_pressure_loss":("rdks",{"pressure_drop_pattern"}),
    "rdks_no_reception":("rdks",{"reception_gap"}),
    "rdks_assignment_conflict":("rdks",{"assignment_conflict"}),
    "rdks_temperature_change":("rdks",set()),
}
UNITS={
    "motor":{"rpm":"U/min","coolant":"°C","reference_temp":"°C","trim":"%","closed_loop":"0/1"},
    "ev":{"pack_voltage_v":"V","pack_current_a":"A","charge_power_kw":"kW","requested_kw":"kW",
          "pack_temperature_c":"°C","soc_user_pct":"%","cell_1":"V","cell_2":"V","cell_3":"V","cell_4":"V","aux_voltage_v":"V"},
    "rdks":{"pressure":"kPa","temperature":"°C","received":"0/1","assignment_ok":"0/1","reference_pressure":"kPa"},
}
# Synthetic rules are kept distinct from vehicle reference profiles.
LIMITS={"motor_trim_high":12,"motor_trim_difference":8,"temperature_difference":15,
        "cell_spread_mv":100,"cell_recovery_mv":40,"load_current_a":50,
        "thermal_change_c":8,"charge_difference_kw":2,
        "pressure_drop_kpa":20,"temperature_change_c":3,"pressure_agreement_kpa":5}

def make(name):
    if name not in SCENARIOS:raise ValueError("Unknown dynamic scenario")
    domain=SCENARIOS[name][0];rows=[]
    for i in range(12):
        if domain=="motor":
            # 0..3 warmup, 4..7 warm idle, 8..11 elevated speed.
            temp=min(85,30+15*i);rpm=800 if i<8 else 2200
            trim=2
            if name=="motor_idle_trim" and 4<=i<8:trim=22
            if name=="motor_common_trim" and i>=4:trim=22
            row={"rpm":rpm,"coolant":temp if name!="motor_sensor_flat" else 30,
                 "reference_temp":temp,"trim":None if name=="motor_missing" and i==5 else trim,
                 "closed_loop":int(i>=4)}
        elif domain=="ev":
            # Positive current/power means charge; negative means discharge.
            current=-80 if 3<=i<6 else 0 if i<8 else 25
            temp=25;request=10 if i>=8 else 0
            power=400*current/1000 if i>=8 else 0
            if name=="ev_charge_limit" and i>=8:
                temp=40;request=3;current=7.5;power=3
            if name=="ev_charge_mismatch" and i>=8:current=2.5;power=10
            cells=[3.7,3.71,3.69,3.70]
            if name=="ev_cell_drop" and 3<=i<6:cells[1]=3.49
            if name=="ev_missing_cells" and i==4:cells[1]=None
            row={"pack_voltage_v":400,"pack_current_a":current,"charge_power_kw":power,
                 "requested_kw":request,"pack_temperature_c":temp,"soc_user_pct":40+max(i-7,0)*.1,
                 "aux_voltage_v":13.8,**{f"cell_{j+1}":v for j,v in enumerate(cells)}}
        else:
            pressure=240;temperature=20;received=1;assignment=1;reference=240
            if name=="rdks_pressure_loss":pressure=reference=240-3*i
            if name=="rdks_no_reception" and i>=7:received=0;pressure=None;temperature=None
            if name=="rdks_assignment_conflict" and i>=7:assignment=0
            if name=="rdks_temperature_change":temperature=20+i;pressure=reference=240+i
            row={"pressure":pressure,"temperature":temperature,"received":received,
                 "assignment_ok":assignment,"reference_pressure":reference}
        rows.append({"time_s":i*10,**row})
    return {"schema":"jodiag.dynamic_sim.v1","kind":"simulation","scenario":name,
            "domain":domain,"samples":rows,"clock":"synthetic_shared_clock",
            "source":"JoDiag invented test fixture"}

def validate(d):
    if not isinstance(d,dict) or d.get("schema")!="jodiag.dynamic_sim.v1" or d.get("kind")!="simulation" or d.get("clock")!="synthetic_shared_clock":
        raise ValueError("Only synchronized simulation fixtures supported")
    domain=d.get("domain")
    if domain not in UNITS or d.get("scenario") not in SCENARIOS or SCENARIOS[d["scenario"]][0]!=domain:
        raise ValueError("Unknown simulation domain")
    rows=d.get("samples")
    if not isinstance(rows,list) or len(rows)!=12:raise ValueError("Twelve synthetic snapshots required")
    for i,r in enumerate(rows):
        if not isinstance(r,dict) or set(r)!=set(UNITS[domain])|{"time_s"} or type(r["time_s"]) is not int or r["time_s"]!=i*10:
            raise ValueError("Invalid shared time grid or channels")
        for k,v in r.items():
            if k=="time_s":continue
            if v is not None and not quality.finite(v):raise ValueError("Nonfinite sample")
            if UNITS[domain][k]=="0/1" and (type(v) is not int or v not in (0,1)):raise ValueError("Invalid state")
        if domain=="rdks":
            if r["received"]==0 and (r["pressure"] is not None or r["temperature"] is not None):
                raise ValueError("Missing RF sample must not contain a measurement")
            if r["received"]==1:
                rdks.sample({"model":"Renault-0435R","id":"ABCDEF","pressure_kPa":r["pressure"],"temperature_C":r["temperature"],"rssi":-50})
    return d

def analyze(data):
    d=validate(data);rows=d["samples"];domain=d["domain"];findings=[]
    def add(code,observations,next_check):
        findings.append({"code":code,"observations":observations,"next_check":next_check,
                         "hypothesis_only":True,"component_fault_verified":False})
    def missing(rr,keys):return any(r[k] is None for r in rr for k in keys)
    if domain=="motor":
        warm=rows[4:];idle=rows[4:8];load=rows[8:]
        if missing(warm,("trim","rpm","closed_loop")) or not all(r["closed_loop"]==1 for r in warm):
            add("insufficient_evidence",{"window":"warm idle and elevated speed"},"Obtain complete synchronized closed-loop data.")
        else:
            idle_avg=sum(r["trim"] for r in idle)/4;load_avg=sum(r["trim"] for r in load)/4
            if all(600<=r["rpm"]<=1000 for r in idle) and all(1800<=r["rpm"]<=2600 for r in load):
                if idle_avg>LIMITS["motor_trim_high"] and idle_avg-load_avg>LIMITS["motor_trim_difference"]:
                    add("idle_trim_pattern",{"idle_mean_pct":idle_avg,"elevated_mean_pct":load_avg},"Compare intake leakage, purge and measurement hypotheses; no part replacement inferred.")
                elif min(idle_avg,load_avg)>LIMITS["motor_trim_high"]:
                    add("common_trim_pattern",{"idle_mean_pct":idle_avg,"elevated_mean_pct":load_avg},"Compare fuel supply, air measurement and sensor hypotheses.")
            else:
                add("insufficient_evidence",{"window":"speed conditions"},"Collect the specified synthetic idle and elevated-speed windows.")
        if missing(warm,("coolant","reference_temp")):
            add("insufficient_evidence",{"window":"temperature comparison"},"Obtain an independent temperature measurement.")
        else:
            diffs=[abs(r["coolant"]-r["reference_temp"]) for r in warm]
            if all(x>LIMITS["temperature_difference"] for x in diffs):
                add("temperature_disagreement",{"min_difference_c":min(diffs)},"Check sensor, wiring and independent reference; do not identify a failed component from disagreement alone.")
    elif domain=="ev":
        evdata={"schema":"jodiag.ev.v1","kind":"simulation","source":"synthetic fixture",
                "vehicle_variant":"synthetic four-channel cell fixture; not a physical pack","current_sign":"positive_charge",
                "power_sign":"positive_charge","expected_cells":4,"samples":[]}
        for r in rows:
            evdata["samples"].append({"time_s":r["time_s"],**{k:r[k] for k in ev.FIELDS if k in r},
                                      "cells_v":{str(i):r[f"cell_{i}"] for i in range(1,5)}})
        snapshots=ev.analyze(evdata)["cell_snapshots"]
        loaded=snapshots[3:6];rest=snapshots[6:8]
        if not all(s["complete"] for s in loaded+rest) or missing(rows[3:8],("pack_current_a",)):
            add("insufficient_evidence",{"window":"cell load and recovery"},"Collect complete cell sets with synchronized current.")
        elif (all(r["pack_current_a"]<=-LIMITS["load_current_a"] for r in rows[3:6])
              and all(abs(r["pack_current_a"])<1 for r in rows[6:8])
              and all(s["delta_mv"]>LIMITS["cell_spread_mv"] for s in loaded)
              and all(s["delta_mv"]<LIMITS["cell_recovery_mv"] for s in rest)
              and len({s["lowest_cell"] for s in loaded})==1):
            add("load_related_cell_spread",{"lowest_synthetic_cell":loaded[0]["lowest_cell"],
                 "loaded_min_spread_mv":min(s["delta_mv"] for s in loaded),
                 "rest_max_spread_mv":max(s["delta_mv"] for s in rest)},"Compare repeatability and measurement accuracy; no battery health or safety verdict.")
        charging=rows[8:]
        if missing(charging,("pack_voltage_v","pack_current_a","charge_power_kw","requested_kw","pack_temperature_c")) or missing(rows[7:8],("pack_temperature_c",)):
            add("insufficient_evidence",{"window":"charge comparison"},"Obtain synchronized power/current/temperature and request data.")
        else:
            errors=[abs(r["charge_power_kw"]-r["pack_voltage_v"]*r["pack_current_a"]/1000) for r in charging]
            if all(e>LIMITS["charge_difference_kw"] for e in errors):
                add("charge_power_disagreement",{"min_difference_kw":min(errors)},"Verify measurement locations, sign and synchronization before diagnosis.")
            elif (all(r["pack_temperature_c"]-rows[7]["pack_temperature_c"]>LIMITS["thermal_change_c"] for r in charging)
                  and all(0<r["requested_kw"]<=3 for r in charging)
                  and all(abs(r["charge_power_kw"]-r["requested_kw"])<=.5 for r in charging)):
                add("temperature_and_charge_limit",{"request_kw":charging[-1]["requested_kw"],"temperature_c":charging[-1]["pack_temperature_c"]},
                    "Compare permitted charge power and thermal management; correlation is not proof of cause.")
    else:
        if any(r["assignment_ok"]==0 for r in rows):
            add("assignment_conflict",{"unconfirmed_samples":sum(r["assignment_ok"]==0 for r in rows)},"Verify sensor-to-wheel assignment independently.")
        elif any(r["received"]==0 for r in rows):
            add("reception_gap",{"missing_samples":sum(r["received"]==0 for r in rows)},"Compare RF reception, sensor activation and vehicle receiver; absence is not zero pressure.")
        elif missing(rows,("pressure","temperature","reference_pressure")):
            add("insufficient_evidence",{"window":"pressure comparison"},"Obtain complete temperature and pressure samples.")
        elif (rows[0]["pressure"]-rows[-1]["pressure"]>=LIMITS["pressure_drop_kpa"]
              and max(r["temperature"] for r in rows)-min(r["temperature"] for r in rows)<=LIMITS["temperature_change_c"]
              and all(abs(r["pressure"]-r["reference_pressure"])<=LIMITS["pressure_agreement_kpa"] for r in rows)
              and all(a["pressure"]>=b["pressure"] for a,b in zip(rows,rows[1:]))):
            add("pressure_drop_pattern",{"drop_kpa":rows[0]["pressure"]-rows[-1]["pressure"]},
                "Confirm with independent pressure gauge; inspect tire and valve safely.")
    return {"schema":"jodiag.dynamic_review.v1","kind":"simulation","scenario":d["scenario"],"domain":domain,
            "findings":findings,"limits_kind":"synthetic_test_only","limits":dict(LIMITS),
            "vehicle_requests_sent":0,"hardware_access":False,"repair_verified":False,
            "note":"Synthetic synchronized observations only. No OEM thresholds, no component verdict, no real vehicle applicability."}

def run(name):
    d=make(name);r=analyze(d)
    series=[{"label":k,"unit":unit,"axis":AXIS,"points":[[row["time_s"],row[k]] for row in d["samples"]]} for k,unit in UNITS[d["domain"]].items()]
    expected=SCENARIOS[name][1];actual={x["code"] for x in r["findings"]}
    return {**r,"scenario":"dynamic_"+name,"passed":actual==expected,"expected":sorted(expected),
            "actual":sorted(actual),"series":series}

def run_all():return [run(n) for n in SCENARIOS]
