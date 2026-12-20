"""Private, explicitly scoped repair evidence and follow-up planning.
Never promotes a case into a general manufacturer definition.
"""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
from . import workshop,history,reports,fault_reasoning,knowledge_store

def digest(raw):return hashlib.sha256(raw).hexdigest()

def verified_report(path,case,phase):
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>32*1024*1024:raise ValueError("Invalid report file")
    raw=p.read_bytes()
    if len(raw)>32*1024*1024:raise ValueError("Report too large")
    r=json.loads(raw)
    if r.get("schema")!="jodiag.report.v1" or r.get("vehicle",{}).get("id")!=case["vehicle"]["id"]:raise ValueError("Vehicle or schema mismatch")
    if r.get("source")!="live_recording":raise ValueError("Explicit live-recording report required")
    when=datetime.fromisoformat(r["created_utc"])
    if when.utcoffset() is None:raise ValueError("Report date requires timezone")
    h=digest(raw)
    matches=[(i,e) for i,e in enumerate(case["events"]) if e.get("kind")=="report" and e.get("phase")==phase and e.get("sha256")==h]
    if len(matches)!=1:raise ValueError("Exact attached report required")
    # Verify derived summaries against the stored transactions. This checks
    # internal consistency, not authenticity or the physical vehicle.
    v={**case["vehicle"],"kind":"car","confidence":"unconfirmed"}
    rebuilt=reports.build(v,r["transactions"],r["source"])
    if any(rebuilt[k]!=r[k] for k in ("dtc_observations","measurements")):raise ValueError("Report summaries differ from transactions")
    return r,h,matches[0][0]

def review(case,before,after,*,ecu,code,conditions_note,observed_outcome,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm same vehicle and comparable operating conditions")
    workshop.validate(case)
    if observed_outcome not in ("resolved","persists","uncertain"):raise ValueError("Document observed symptom outcome")
    note=workshop.text(conditions_note,"comparison conditions")
    a,ha,ia=verified_report(before,case,"before");b,hb,ib=verified_report(after,case,"after")
    if ha==hb or ia>=ib or datetime.fromisoformat(a["created_utc"])>=datetime.fromisoformat(b["created_utc"]):raise ValueError("Distinct chronological reports required")
    work=[e for e in case["events"][ia+1:ib] if e["kind"]=="repair"]
    if not work:raise ValueError("Document repair between attached reports")
    cmp=workshop.compare(a,b,conditions_confirmed=True,conditions_note=note)
    found=next((x for x in cmp["dtc_comparison"]["compared_ecus"] if x["ecu"]==ecu),None)
    if found is None or code not in found["both"]+found["only_before"]:raise ValueError("Observed baseline code and comparable ECU required")
    code_absent=code in found["only_before"]
    new_codes=found["only_after"]
    status="candidate_repeat_support" if code_absent and observed_outcome=="resolved" and not new_codes else "followup_required"
    return {"schema":"jodiag.repair_learning.v1","case_id":case["case_id"],"vehicle_id":case["vehicle"]["id"],
        "ecu":ecu,"code":code,"before_sha256":ha,"after_sha256":hb,"case_sha256":digest(knowledge_store.canonical(case)),
        "conditions":note,"operator_symptom_outcome":observed_outcome,"code_absent_in_repeat":code_absent,"new_codes":new_codes,
        "work_count":len(work),"comparison":cmp,"status":status,"repair_verified":False,
        "causal_conclusion_verified":False,"automatic_execution":False,
        "note":"Manually associated reports with matching content hashes and comparable scope. No proof of causation, authenticity or general compatibility."}

def save(report,folder):
    if report.get("schema")!="jodiag.repair_learning.v1":raise ValueError("Expected repair review")
    root=Path(folder);root.mkdir(parents=True,exist_ok=True)
    # Identical comparison is idempotent; different conclusions remain separate.
    raw=knowledge_store.canonical(report)
    p=root/(digest(raw)+".json")
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError("Existing review differs")
        return p
    with p.open("xb") as f:f.write(raw)
    return p

def next_checks(finding,observations=()):
    assessment=fault_reasoning.assess(finding,list(observations))
    steps=[]
    def add(priority,kind,action,**kw):steps.append({"priority":priority,"kind":kind,"action":action,**kw})
    for c in assessment["candidates"]:
        if c["state"]=="conflicting_manual_evidence":
            add(0,"conflict","Widersprüchliche Prüfbelege abgleichen",candidate=c["name"],evidence=c["manual_checks"])
    if finding["missing_context_parameters"]:
        add(1,"coverage","Fehlende Kontextparameter prüfen",parameters=finding["missing_context_parameters"])
    if finding["required_conditions"]:
        add(1,"conditions","Betriebsbedingungen und genaue Fahrzeugdefinition dokumentieren",conditions=finding["required_conditions"])
    for c in assessment["candidates"]:
        if c["name"]=="Andere oder kombinierte Ursache":continue
        if c["state"]=="unconfirmed":
            add(2,"independent_check","Unabhängigen Befund für diese Hypothese erheben",candidate=c["name"])
        elif c["state"]=="supported_candidate":
            add(2,"confirmation","Unterstützenden Befund unabhängig überprüfen",candidate=c["name"])
        elif c["state"]=="contradicted_candidate_not_excluded":
            add(3,"recheck","Gegenbeleg und Geltungsbereich prüfen",candidate=c["name"])
    for action in finding["next_checks"]:add(3,"reference_check",action)
    return {"schema":"jodiag.next_checks.v1","ecu":finding["ecu"],"code":finding["code"],
        "steps":sorted(steps,key=lambda s:s["priority"]),"assessment":assessment,"automatic_execution":False,
        "fault_cause_verified":False,"vehicle_requests_sent":0}

def document_context(index,query,*,scope=None):
    """Only explicit reviewed reference candidates. Never add evidence automatically."""
    result=knowledge_store.search(index,query,kind="recorded",scope=scope,include_general=True)
    rows=[r for r in result["matches"] if r["review_status"]=="reviewed_reference" and r["kind"] in ("manufacturer_reference","general_reference")]
    return {"schema":"jodiag.document_context.v1","query":query,"references":rows,
        "evidence_added":False,"automatic_execution":False,"repair_verified":False,
        "note":"Reviewed reading references only; confirm actual schematic page, test point, electrical safety and applicable revision before measurements."}

def find(folder,vehicle_id,code):
    """Retrieve saved comparison candidates, not independently revalidated repairs."""
    if not isinstance(vehicle_id,str) or not vehicle_id or not isinstance(code,str) or not code:raise ValueError("Vehicle and code required")
    root=Path(folder);matches=[];invalid=0
    files=sorted(root.glob("*.json"))
    if len(files)>5000:raise ValueError("Too many review files")
    for p in files:
        try:
            if p.is_symlink() or p.stat().st_size>8*1024*1024:raise ValueError("Invalid review file")
            raw=p.read_bytes()
            if p.stem!=digest(raw):raise ValueError("Review fingerprint differs")
            r=json.loads(raw)
            if r.get("schema")!="jodiag.repair_learning.v1" or r.get("repair_verified") is not False or r.get("causal_conclusion_verified") is not False:raise ValueError("Invalid review")
            if r["vehicle_id"]==vehicle_id and r["code"]==code:
                matches.append({**r,"saved_review_sha256":p.stem,"originals_rechecked":False})
        except (ValueError,OSError,KeyError,AttributeError):invalid+=1
    return {"matches":matches,"invalid_files":invalid,"repair_verified":False,"automatic_execution":False}
