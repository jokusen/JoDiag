"""Explainable evidence-based inspection candidates, not fault probabilities."""
from collections import defaultdict,Counter
import re,json
from . import assistant,dtc_info,knowledge,diagnostic_store
from .telemetry import obd_series

# Generic standardized DTC context only; not OEM raw-code interpretation.
RULES={
 "P0171":("fuel_control",("Ansaugsystem / Falschluft","Kraftstoffversorgung","Messwert- oder Signalabweichung")),
 "P0172":("fuel_control",("Kraftstoffversorgung / Gemischbildung","Messwert- oder Signalabweichung")),
 "P0133":("lambda",("Abgasundichtigkeit","Sondensignal / Leitung","Gemischregelung")),
 "P0115":("coolant",("Temperaturgeber / Signalpfad","Versorgung / Masse","Messwertzuordnung")),
 "P0116":("coolant",("Temperaturgeber / Signalpfad","Thermischer Betriebszustand","Messwertzuordnung")),
 "P0420":("lambda",("Gemischbildung / Aussetzer","Abgasundichtigkeit","Sondensignal","Katalysatorwirkung")),
}

def review(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise ValueError("Select bounded OBD recording")
    cards={c["id"]:c for c in knowledge.catalog()}
    channels=obd_series(rows);by_ecu=defaultdict(list)
    for t in dtc_info.summarize(rows):
        if t.get("status")!="ok":continue
        for c in t.get("codes") or []:by_ecu[(t["ecu"],c["code"])].append(t["transaction"])
    findings=[]
    for (ecu,code),indices in sorted(by_ecu.items()):
        rule=RULES.get(code);card=cards.get(rule[0]) if rule else None
        observed=sorted({t["command"] for t in rows for r in t["records"] if r.get("ecu")==ecu and r.get("status")=="ok"})
        values=[]
        for s in channels:
            if not s.label.startswith(ecu+" / "):continue
            v=[y for _,y in s.points if y is not None]
            values.append({"channel":s.label,"unit":s.unit,"observed":len(v),"missing":len(s.points)-len(v),"min":min(v) if v else None,"max":max(v) if v else None})
        findings.append({"ecu":ecu,"code":code,"code_transactions":sorted(set(indices)),"definition":dtc_info.explain(code),
            "candidate_causes":[{"name":n,"state":"unconfirmed","support":["generic_code_context"],"contradictions":[],"required":"independent inspection"} for n in ((*rule[1],"Andere oder kombinierte Ursache") if rule else ("Herstellerdefinition prüfen","Andere oder kombinierte Ursache"))],
            "recorded_channels":values,"observed_parameters":observed,
            "missing_context_parameters":sorted(set(card["pids"])-set(observed)) if card else [],
            "operating_context":knowledge.context(rows,ecu),"required_conditions":card["conditions"] if card else [],
            "next_checks":card["checks"] if card else [dtc_info.explain(code)["check"] or "Exakte Herstellerdefinition prüfen"],
            "sources":card["sources"] if card else [],"fault_cause_verified":False})
    return {"schema":"jodiag.fault_reasoning.v1","findings":findings,"communication_and_coverage":assistant.plan(rows),
        "causal_conclusions":0,"vehicle_requests_sent":0,"automatic_execution":False,
        "note":"Recorded parameters are asynchronous. A code is a symptom, not a component verdict. Missing observations never exclude causes."}

def history(*,store=None):
    """Actual multi-brand history: exact source scope, descriptions retained as evidence."""
    with diagnostic_store.connection(store,readonly=True) as db:
        records=[dict(r) for r in db.execute("SELECT o.brand,o.version,o.model,o.system,o.code,o.description,o.status,o.sha,r.count_matches FROM observations o JOIN reports r ON r.sha=o.sha ORDER BY o.brand,o.version,o.model,o.system,o.code,o.sha")]
    groups=defaultdict(list)
    for r in records:groups[tuple(r[k] for k in ("brand","version","model","system","code"))].append(r)
    result=[]
    for (brand,version,model,system,code),items in sorted(groups.items()):
        desc=sorted({r["description"] for r in items})
        result.append({"brand":brand,"package_version":version,"model":json.loads(model),"system":system,"code_raw":code,
            "descriptions":desc,"description_conflict":len(desc)>1,"observations":len(items),
            "distinct_reports":len({r["sha"] for r in items}),"count_consistent_observations":sum(bool(r["count_matches"]) for r in items),"source_hashes":sorted({r["sha"] for r in items}),
            "status_counts":dict(Counter(r["status"] for r in items)),"meaning_verified":False,
            "next_check":"Herstellerdefinition, ECU-Version, Betriebsbedingungen und unabhängigen Befund prüfen"})
    return {"schema":"jodiag.historical_fault_review.v1","groups":result,"observation_count":len(records),
            "group_count":len(result),"description_variants":sum(x["description_conflict"] for x in result),
            "fault_cause_verified":False,"vehicle_requests_sent":0}

def assess(finding,observations):
    """Manually associated independent checks; no automatic elimination."""
    if not isinstance(observations,list) or len(observations)>128:raise ValueError("Bounded checks required")
    names={x["name"] for x in finding["candidate_causes"]}
    evidence=defaultdict(list);seen=set()
    for r in observations:
        if not isinstance(r,dict) or set(r)!={"candidate","outcome","source_sha256","conditions","note"} or r["candidate"] not in names or r["outcome"] not in ("supports","contradicts","unknown"):
            raise ValueError("Invalid manual check")
        if not isinstance(r["source_sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",r["source_sha256"]):raise ValueError("Source hash required")
        if any(not isinstance(r[k],str) or not r[k].strip() or len(r[k])>1000 for k in ("conditions","note")):raise ValueError("Document conditions and observation")
        key=(r["candidate"],r["source_sha256"],r["outcome"],r["conditions"],r["note"])
        if key in seen:continue
        seen.add(key);evidence[r["candidate"]].append(r)
    result=[]
    for item in finding["candidate_causes"]:
        checks=evidence[item["name"]];outcomes={r["outcome"] for r in checks}
        state="conflicting_manual_evidence" if {"supports","contradicts"}<=outcomes else "supported_candidate" if "supports" in outcomes else "contradicted_candidate_not_excluded" if "contradicts" in outcomes else "unconfirmed"
        if item["name"]=="Andere oder kombinierte Ursache":state="unconfirmed"
        result.append({**item,"state":state,"manual_checks":checks})
    return {"schema":"jodiag.cause_assessment.v1","ecu":finding["ecu"],"code":finding["code"],
        "candidates":result,"fault_cause_verified":False,"repair_verified":False,
        "note":"Manually attributed observations only. Hash reference does not independently verify source or causal interpretation."}
