"""Explainable hypothesis discrimination in a synthetic diagnostic workshop.

The prediction table is deliberately simplified and invented for tests.
It is not a manufacturer fault tree, a probability model, or a live test
instruction. Observations must be explicit; unknowns do not rule out causes.
"""
import hashlib
import json
from . import dynamic_lab

# Each test has a finite alphabet of hypothetical observations. A missing
# prediction means the hypothesis cannot safely be excluded by that test.
MODELS={
    "motor_trim":{
        "domain":"motor","pattern":"idle_trim_pattern",
        "hypotheses":{"intake_leak":"Ansaugsystem undicht","purge_leak":"Tankentlüftung undicht",
                      "fuel_supply":"Kraftstoffversorgung","measurement_bias":"Messwertabweichung",
                      "other":"Andere oder kombinierte Ursache"},
        "tests":{
            "trim_profile":("Gemischkorrektur im Leerlauf und bei erhöhter Drehzahl",1,("idle_high","both_high","normal"),
                            {"intake_leak":"idle_high","purge_leak":"idle_high","fuel_supply":"both_high","measurement_bias":None,"other":None}),
            "intake_integrity":("Unabhängiger Dichtheitsnachweis des Ansaugsystems",2,("abnormal","normal"),
                                {"intake_leak":"abnormal","purge_leak":"normal","fuel_supply":"normal","measurement_bias":"normal","other":None}),
            "purge_integrity":("Dokumentierte Prüfung der Tankentlüftung",2,("abnormal","normal"),
                               {"intake_leak":"normal","purge_leak":"abnormal","fuel_supply":"normal","measurement_bias":"normal","other":None}),
            "fuel_reference":("Kraftstoffversorgung mit geeigneter Referenz vergleichen",3,("abnormal","normal"),
                              {"intake_leak":"normal","purge_leak":"normal","fuel_supply":"abnormal","measurement_bias":"normal","other":None}),
            "sensor_reference":("Unabhängigen Messwertvergleich durchführen",2,("abnormal","normal"),
                                {"intake_leak":"normal","purge_leak":"normal","fuel_supply":"normal","measurement_bias":"abnormal","other":None})}},
    "ev_charge":{
        "domain":"ev","pattern":"charge_power_disagreement",
        "hypotheses":{"measurement_bias":"Messwert- oder Zuordnungsabweichung","supply_limit":"Versorgungsbegrenzung",
                      "thermal_limit":"Temperaturabhängige Begrenzung","charge_path":"Ladepfad auffällig",
                      "other":"Andere oder kombinierte Ursache"},
        "tests":{
            "power_balance":("Zeitgleiche Leistungs-, Strom- und Spannungsdaten vergleichen",1,("disagreement","limited","normal"),
                             {"measurement_bias":"disagreement","supply_limit":"limited","thermal_limit":"limited","charge_path":"limited","other":None}),
            "source_reference":("Unabhängige externe Ladeleistungsanzeige vergleichen",1,("disagreement","agreement"),
                                {"measurement_bias":"disagreement","supply_limit":"agreement","thermal_limit":"agreement","charge_path":"agreement","other":None}),
            "permitted_power":("Angeforderte und freigegebene Ladeleistung vergleichen",1,("limited","not_limited"),
                               {"measurement_bias":None,"supply_limit":"limited","thermal_limit":"limited","charge_path":"not_limited","other":None}),
            "thermal_context":("Dokumentierte Temperatur- und Begrenzungszustände prüfen",2,("limit_reported","not_reported"),
                                {"measurement_bias":None,"supply_limit":"not_reported","thermal_limit":"limit_reported","charge_path":"not_reported","other":None})}},
    "rdks":{
        "domain":"rdks","pattern":"pressure_drop_pattern",
        "hypotheses":{"pressure_loss":"Tatsächlicher Druckverlust","sensor_bias":"Drucksensorabweichung",
                      "rf_gap":"Empfangsproblem","assignment":"Falsche Radzuordnung","other":"Andere oder kombinierte Ursache"},
        "tests":{
            "rf_observation":("Empfang und Zuordnung der Sensordaten prüfen",1,("received","gap","assignment_conflict"),
                              {"pressure_loss":"received","sensor_bias":"received","rf_gap":"gap","assignment":"assignment_conflict","other":None}),
            "pressure_reference":("Reifendruck mit unabhängigem Manometer vergleichen",1,("drop_confirmed","disagreement","stable"),
                                  {"pressure_loss":"drop_confirmed","sensor_bias":"disagreement","rf_gap":"stable","assignment":None,"other":None}),
            "assignment_reference":("Sensor-Rad-Zuordnung unabhängig bestätigen",1,("conflict","matched"),
                                    {"pressure_loss":"matched","sensor_bias":"matched","rf_gap":"matched","assignment":"conflict","other":None})}}
}
MODELS.update({
    "motor_temp":{
        "domain":"motor","pattern":"temperature_disagreement",
        "hypotheses":{"sensor":"Temperaturgeber oder Signalpfad","reference":"Unabhängige Referenz fehlerhaft",
                      "location":"Messort oder zeitliche Zuordnung","other":"Andere oder kombinierte Ursache"},
        "tests":{
            "temperature_pair":("Zeitgleiche Temperaturwerte vergleichen",1,("disagreement","agreement"),
                                {"sensor":"disagreement","reference":"disagreement","location":"disagreement","other":None}),
            "reference_check":("Referenzmessung unabhängig überprüfen",1,("abnormal","normal"),
                               {"sensor":"normal","reference":"abnormal","location":"normal","other":None}),
            "measurement_context":("Messort und Zeitbezug dokumentieren",1,("mismatch","matched"),
                                   {"sensor":"matched","reference":"matched","location":"mismatch","other":None}),
            "signal_reference":("Temperatursignal mit geeigneter unabhängiger Referenz vergleichen",2,("abnormal","normal"),
                                {"sensor":"abnormal","reference":"normal","location":"normal","other":None})}},
    "ev_cell":{
        "domain":"ev","pattern":"load_related_cell_spread",
        "hypotheses":{"cell_behavior":"Belastungsabhängiges Zellverhalten","measurement_bias":"Messkanalabweichung",
                      "context":"Zeit- oder Lastzuordnung fehlerhaft","other":"Andere oder kombinierte Ursache"},
        "tests":{
            "load_pattern":("Vollständige Zellmesssätze bei Last und Erholung vergleichen",1,("spread","no_spread"),
                            {"cell_behavior":"spread","measurement_bias":"spread","context":"spread","other":None}),
            "repeatability":("Vorhandene Diagnoseaufzeichnungen bei vergleichbarer Last prüfen",1,("repeated","not_repeated"),
                              {"cell_behavior":"repeated","measurement_bias":"repeated","context":"not_repeated","other":None}),
            "measurement_quality":("Messdatenqualität und Zeitbezug der Steuergeräte prüfen",1,("mismatch","matched"),
                                   {"cell_behavior":"matched","measurement_bias":"mismatch","context":"mismatch","other":None}),
            "qualified_reference":("Dokumentierten Befund eines HV-Fachbetriebs vergleichen",3,("cell_pattern","measurement_pattern"),
                                  {"cell_behavior":"cell_pattern","measurement_bias":"measurement_pattern","context":None,"other":None})}}
})
UNKNOWN="unknown"

def _model(name):
    if name not in MODELS:raise ValueError("Select known synthetic hypothesis model")
    return MODELS[name]

def evidence(test,outcome,source):
    return {"test":test,"outcome":outcome,"source":source,"kind":"simulation"}

def review(name,observations=()):
    m=_model(name)
    if not isinstance(observations,(tuple,list)) or len(observations)>128:raise ValueError("Bounded evidence list required")
    grouped={};unknown=[]
    for o in observations:
        if not isinstance(o,dict) or set(o)!={"test","outcome","source","kind"} or o["kind"]!="simulation":
            raise ValueError("Only explicit simulation evidence supported")
        test=o["test"]
        if test not in m["tests"] or o["outcome"] not in (*m["tests"][test][2],UNKNOWN):
            raise ValueError("Unknown observation")
        if not isinstance(o["source"],str) or not o["source"].strip() or len(o["source"])>512:
            raise ValueError("Evidence source required")
        if o["outcome"]==UNKNOWN:unknown.append(test);continue
        grouped.setdefault(test,set()).add(o["outcome"])
    conflicts=sorted(k for k,v in grouped.items() if len(v)>1)
    if conflicts:
        return {"schema":"jodiag.hypothesis_review.v1","kind":"simulation","model":name,"status":"conflicting_evidence",
                "conflicts":conflicts,"hypotheses":[],"next_tests":[],"observations":list(observations),
                "vehicle_requests_sent":0,"hardware_access":False,"repair_verified":False}
    known={k:next(iter(v)) for k,v in grouped.items()}
    rows=[];remaining=[]
    for ident,label in m["hypotheses"].items():
        support=[];contradictions=[];unresolved=[]
        for test,outcome in known.items():
            predicted=m["tests"][test][3][ident]
            if predicted is None:unresolved.append(test)
            elif predicted==outcome:support.append(test)
            else:contradictions.append(test)
        state="inconsistent_with_model" if contradictions else "consistent_with_model" if support else "unresolved"
        rows.append({"id":ident,"name":label,"state":state,"support":sorted(support),
                     "contradictions":sorted(contradictions),"unresolved":sorted(unresolved)})
        if not contradictions:remaining.append(ident)
    # Count pairs with different *known* predictions. A wildcard contributes
    # zero separation; never treat an unknown prediction as an outcome.
    # This is deterministic discrimination, not a fault probability.
    ranked=[]
    for test,(label,effort,outcomes,pred) in m["tests"].items():
        if test in known:continue
        pairs=sum(pred[a] is not None and pred[b] is not None and pred[a]!=pred[b]
                  for i,a in enumerate(remaining) for b in remaining[i+1:])
        if not pairs:continue
        ranked.append({"test":test,"name":label,"distinguishable_pairs":pairs,
                       "effort_weight":effort,"score":pairs/effort,
                       "possible_observations":list(outcomes),"previously_unknown":test in unknown})
    ranked.sort(key=lambda r:(-r["score"],-r["distinguishable_pairs"],r["effort_weight"],r["test"]))
    return {"schema":"jodiag.hypothesis_review.v1","kind":"simulation","model":name,
            "status":"additional_test_available" if ranked else "no_discriminating_test_in_model",
            "hypotheses":rows,"remaining_count":len(remaining),"observations":list(observations),
            "next_tests":ranked,"conflicts":[],"vehicle_requests_sent":0,"hardware_access":False,
            "repair_verified":False,"note":"Synthetic single-cause prediction table with an open other/combined alternative. Scores count separable hypothesis pairs per illustrative effort; no probabilities or confirmed component faults."}

def from_dynamic(data,model=None):
    d=dynamic_lab.validate(data);r=dynamic_lab.analyze(d)
    findings={x["code"] for x in r["findings"]}
    # Only a positive observed pattern is imported. Absence of a finding
    # is not automatically a valid negative result.
    name=model or {"motor":"motor_trim","ev":"ev_charge","rdks":"rdks"}[d["domain"]]
    if model is None and "temperature_disagreement" in findings:name="motor_temp"
    if model is None and "load_related_cell_spread" in findings:name="ev_cell"
    if _model(name)["domain"]!=d["domain"]:raise ValueError("Different diagnostic domain")
    o=[]
    for code,test,value in (("idle_trim_pattern","trim_profile","idle_high"),
                            ("common_trim_pattern","trim_profile","both_high"),
                            ("charge_power_disagreement","power_balance","disagreement"),
                            ("temperature_and_charge_limit","power_balance","limited"),
                            ("pressure_drop_pattern","rf_observation","received"),
                            ("reception_gap","rf_observation","gap"),
                            ("assignment_conflict","rf_observation","assignment_conflict"),
                            ("temperature_disagreement","temperature_pair","disagreement"),
                            ("load_related_cell_spread","load_pattern","spread")):
        if code in findings and test in MODELS[name]["tests"]:o.append(evidence(test,value,"dynamic_lab:"+d["scenario"]+":"+code))
    # Confirmed pressure drop already incorporates independent reference.
    if name=="rdks" and "pressure_drop_pattern" in findings:o.append(evidence("pressure_reference","drop_confirmed","dynamic_lab:"+d["scenario"]))
    return review(name,o)

def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()

def repeat(name,before,after,*,conditions_confirmed=False):
    m=_model(name);a=dynamic_lab.validate(before);b=dynamic_lab.validate(after)
    if a["domain"]!=m["domain"] or b["domain"]!=m["domain"]:raise ValueError("Different diagnostic domain")
    # Same simulated time grid and comparison conditions. Outcome channels
    # intentionally excluded from equality checks.
    keys={"motor_trim":("rpm","closed_loop","reference_temp"),
          "ev_charge":("pack_voltage_v","requested_kw","pack_temperature_c"),
          "rdks":("temperature","assignment_ok","received"),
          "motor_temp":("rpm","closed_loop","reference_temp"),
          "ev_cell":("pack_current_a","pack_temperature_c","soc_user_pct")}[name]
    reasons=[]
    if conditions_confirmed is not True:reasons.append("conditions_unconfirmed")
    if any(x[k] is None or y[k] is None or x[k]!=y[k] for x,y in zip(a["samples"],b["samples"]) for k in keys):
        reasons.append("different_or_missing_control_conditions")
    if a["samples"]==b["samples"]:reasons.append("identical_samples")
    ar=dynamic_lab.analyze(a);br=dynamic_lab.analyze(b)
    ac={x["code"] for x in ar["findings"]};bc={x["code"] for x in br["findings"]}
    if "insufficient_evidence" in ac|bc:reasons.append("incomplete_evidence")
    pattern=m["pattern"]
    # Confirm the relevant window actually contains evaluable conditions.
    if name in ("motor_trim","motor_temp") and any(not all(r["closed_loop"]==1 for r in d["samples"][4:]) for d in (a,b)):
        reasons.append("target_window_unconfirmed")
    if name=="ev_charge" and any(not all(r["requested_kw"] is not None and r["requested_kw"]>0 for r in d["samples"][8:]) for d in (a,b)):
        reasons.append("target_window_unconfirmed")
    if name=="ev_cell" and any(not all(r["pack_current_a"] is not None and r["pack_current_a"]<=-dynamic_lab.LIMITS["load_current_a"] for r in d["samples"][3:6])
                               or not all(r["pack_current_a"] is not None and abs(r["pack_current_a"])<1 for r in d["samples"][6:8]) for d in (a,b)):
        reasons.append("target_window_unconfirmed")
    if name=="rdks" and any(not all(r["received"]==1 and r["assignment_ok"]==1 for r in d["samples"]) for d in (a,b)):
        reasons.append("target_window_unconfirmed")
    if reasons:status="not_comparable"
    elif pattern not in ac:status="baseline_pattern_not_observed"
    elif pattern in bc:status="pattern_persists"
    elif bc-ac:status="pattern_not_observed_new_findings"
    else:status="pattern_not_observed_in_repeat"
    return {"schema":"jodiag.hypothesis_repeat.v1","kind":"simulation","model":name,"status":status,
            "reasons":reasons,"before_sha256":fingerprint(a),"after_sha256":fingerprint(b),
            "target_pattern":pattern,"before_findings":sorted(ac),"after_findings":sorted(bc),
            "control_channels":list(keys),"repair_verified":False,"vehicle_requests_sent":0,"hardware_access":False,
            "note":"Comparison of synthetic observations under matched test conditions only; disappearance does not prove a repair."}

def run_all():
    motor=from_dynamic(dynamic_lab.make("motor_idle_trim"))
    selected=motor["next_tests"][0]["test"]
    intake=review("motor_trim",motor["observations"]+[evidence("intake_integrity","abnormal","synthetic independent result")])
    conflict=review("motor_trim",[evidence("intake_integrity",x,"synthetic repeat") for x in ("normal","abnormal")])
    unknown=review("motor_trim",[evidence("trim_profile",UNKNOWN,"missing")])
    ev=from_dynamic(dynamic_lab.make("ev_charge_mismatch"))
    tp=from_dynamic(dynamic_lab.make("rdks_pressure_loss"))
    a=dynamic_lab.make("motor_idle_trim");b=dynamic_lab.make("motor_normal")
    fixed=repeat("motor_trim",a,b,conditions_confirmed=True)
    incomplete=repeat("motor_trim",a,dynamic_lab.make("motor_missing"),conditions_confirmed=True)
    changed=repeat("ev_charge",dynamic_lab.make("ev_charge_mismatch"),dynamic_lab.make("ev_charge_limit"),conditions_confirmed=True)
    scenarios=[
        ("motor_next", selected in ("intake_integrity","purge_integrity","sensor_reference")),
        ("motor_discrimination",intake["remaining_count"]==2),
        ("contradiction",conflict["status"]=="conflicting_evidence" and not conflict["next_tests"]),
        ("missing",unknown["remaining_count"]==5),
        ("ev",ev["remaining_count"]==2),
        ("rdks",tp["remaining_count"]==2),
        ("repeat",fixed["status"]=="pattern_not_observed_in_repeat" and not fixed["repair_verified"]),
        ("incomplete",incomplete["status"]=="not_comparable"),
        ("changed_conditions",changed["status"]=="not_comparable"),
        ("cell_model",from_dynamic(dynamic_lab.make("ev_cell_drop"))["model"]=="ev_cell"),
        ("temperature_model",from_dynamic(dynamic_lab.make("motor_sensor_flat"))["model"]=="motor_temp"),
        ("cell_repeat",repeat("ev_cell",dynamic_lab.make("ev_cell_drop"),dynamic_lab.make("ev_normal"),conditions_confirmed=True)["status"]=="pattern_not_observed_in_repeat")]
    return [{"scenario":"hypothesis_"+n,"kind":"simulation","hardware_access":False,"passed":bool(ok)}
            for n,ok in scenarios]
