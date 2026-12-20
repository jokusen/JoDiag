"""Private workshop cases, evidence links and explicitly scoped report comparisons."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import uuid
from copy import deepcopy
from .fleet import validate as validate_fleet
from .history import read as read_report, compare as compare_codes
from .knowledge import catalog

SCHEMA="jodiag.workshop.v1"
STATUSES={"pending","observed","inconclusive","not_applicable"}
MAX_BYTES=4*1024*1024

def now():return datetime.now(timezone.utc).isoformat()

def text(value,name,limit=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError("Invalid "+name)
    return value.strip()

def create(vehicle,complaint,topics=()):
    validate_fleet({"schema":"jodiag.fleet.v1","vehicles":[vehicle]})
    cards={c["id"]:c for c in catalog()}
    topics=list(dict.fromkeys(topics))
    if any(t not in cards for t in topics):raise ValueError("Unknown knowledge topic")
    steps=[]
    for topic in topics:
        card=cards[topic]
        for check in card["checks"]:
            steps.append({"id":f"s{len(steps)+1}","topic":topic,"action":check,
                          "conditions":card["conditions"],"sources":card["sources"]})
    return {"schema":SCHEMA,"case_id":uuid.uuid4().hex,"created_utc":now(),
            "vehicle":{"id":vehicle["id"],"name":vehicle["name"]},
            "complaint":text(complaint,"complaint"),"topics":topics,"steps":steps,
            "events":[],"scope":"Manual inspection record; no roadworthiness or repair certification."}

def validate(case):
    if not isinstance(case,dict) or case.get("schema")!=SCHEMA:raise ValueError("Invalid case schema")
    cid=case.get("case_id")
    if not isinstance(cid,str) or len(cid)!=32 or any(c not in "0123456789abcdef" for c in cid):raise ValueError("Invalid case ID")
    v=case["vehicle"]
    validate_fleet({"schema":"jodiag.fleet.v1","vehicles":[{**v,"kind":"car","confidence":"unconfirmed"}]})
    text(case["complaint"],"complaint")
    if datetime.fromisoformat(case["created_utc"]).utcoffset() is None:raise ValueError("Case date requires timezone")
    steps=case["steps"];events=case["events"]
    if not isinstance(steps,list) or len(steps)>100 or not isinstance(events,list) or len(events)>1000:raise ValueError("Case size limit")
    ids=set()
    for s in steps:
        ident=text(s["id"],"step ID",40)
        if ident in ids:raise ValueError("Duplicate step")
        ids.add(ident);text(s["action"],"action")
    prev=datetime.fromisoformat(case["created_utc"])
    for e in events:
        t=datetime.fromisoformat(e["created_utc"])
        if t.utcoffset() is None or t<prev:raise ValueError("Invalid event chronology")
        prev=t
        text(e["note"],"note")
        kind=e["kind"]
        if kind=="step":
            if e["step_id"] not in ids or e["status"] not in STATUSES:raise ValueError("Invalid step event")
        elif kind=="repair":
            pass
        elif kind=="report":
            if e["phase"] not in ("before","after") or len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Invalid evidence link")
            text(e["file"],"report file",255)
        elif kind=="measurement_evidence":
            if e.get("measurement_kind") not in ("recorded","simulation") or not isinstance(e.get("sha256"),str) or len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Invalid measurement evidence")
            text(e["file"],"measurement file",255)
            if e.get("calibration_independently_verified") is not False:raise ValueError("Unverified calibration")
        elif kind=="diagnostic_inventory":
            if e.get("recording_kind") not in ("recorded","simulation") or e.get("format") not in ("obd_inventory","oem_recording") or not isinstance(e.get("sha256"),str) or len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Invalid diagnostic inventory link")
            text(e["file"],"inventory file",255)
        elif kind=="candidate_analysis":
            if e.get("evidence_scope")!="offline_candidate_only" or not isinstance(e.get("sha256"),str) or len(e["sha256"])!=64 or any(c not in "0123456789abcdef" for c in e["sha256"]):
                raise ValueError("Invalid candidate evidence")
            text(e["file"],"candidate file",255)
        else:raise ValueError("Unknown event kind")
    return case

def append(case,event):
    validate(case)
    out=deepcopy(case)
    out["events"].append({**event,"created_utc":now()})
    return validate(out)

def observe(case,step_id,status,note):
    return append(case,{"kind":"step","step_id":step_id,"status":status,"note":text(note,"observation")})

def repair(case,note):
    return append(case,{"kind":"repair","note":text(note,"repair observation")})

def attach(case,path,phase,note):
    validate(case);p=Path(path)
    r=read_report(p,case["vehicle"]["id"])
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    if any(e.get("sha256")==digest for e in case["events"]):raise ValueError("Report already attached")
    return append(case,{"kind":"report","phase":phase,"sha256":digest,"file":p.name,
                        "report_created_utc":r["created_utc"],"source":r["source"],"note":text(note,"evidence note")})

def attach_candidate(case,path,note,*,confirmed=False):
    """Manual evidence link only; not a measurement, repair or verified definition."""
    if confirmed is not True:raise ValueError("Confirm candidate association")
    validate(case);p=Path(path)
    if p.is_symlink() or p.suffix.lower()!=".json" or p.stat().st_size>MAX_BYTES:raise ValueError("Invalid candidate evidence file")
    raw=p.read_bytes()
    if len(raw)>MAX_BYTES:raise ValueError("Candidate evidence too large")
    obj=json.loads(raw)
    if not isinstance(obj,dict):raise ValueError("Expected JSON object")
    digest=hashlib.sha256(raw).hexdigest()
    if any(e.get("sha256")==digest for e in case["events"]):raise ValueError("Evidence already attached")
    return append(case,{"kind":"candidate_analysis","evidence_scope":"offline_candidate_only","file":p.name,"sha256":digest,"note":text(note,"candidate note")})

def attach_measurement(case,path,note,*,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm measurement association")
    from .function_registry import measurement_evidence
    validate(case)
    r=measurement_evidence(path)
    if any(e.get("sha256")==r["sha256"] for e in case["events"]):raise ValueError("Evidence already attached")
    return append(case,{"kind":"measurement_evidence","file":r["source_file"],"sha256":r["sha256"],
        "measurement_kind":r["analysis"]["kind"],"calibration_status":r["analysis"]["calibration_status"],
        "calibration_independently_verified":False,"note":text(note,"measurement conditions")})

def attach_inventory(case,path,format,note,*,confirmed=False):
    if confirmed is not True:raise ValueError("Confirm recording association")
    validate(case);p=Path(path)
    if p.is_symlink():raise ValueError("Invalid inventory file")
    from . import obd_workbench,oem_recordings
    if format=="obd_inventory":r=obd_workbench.load(p)
    elif format=="oem_recording":r=oem_recordings.load(p)
    else:raise ValueError("Unknown inventory format")
    sha=r["source_sha256"]
    if any(e.get("sha256")==sha for e in case["events"]):raise ValueError("Evidence already attached")
    return append(case,{"kind":"diagnostic_inventory","format":format,"recording_kind":r["kind"],"sha256":sha,"file":p.name,"note":text(note,"association note")})

def status(case):
    validate(case)
    latest={}
    for e in case["events"]:
        if e["kind"]=="step":latest[e["step_id"]]=e
    return {"case_id":case["case_id"],"steps":[{**s,"status":latest.get(s["id"],{}).get("status","pending"),
                "observation":latest.get(s["id"],{}).get("note")} for s in case["steps"]],
            "repair_entries":sum(e["kind"]=="repair" for e in case["events"]),
            "report_links":[e for e in case["events"] if e["kind"]=="report"],
            "candidate_links":[e for e in case["events"] if e["kind"]=="candidate_analysis"],
            "measurement_links":[e for e in case["events"] if e["kind"]=="measurement_evidence"],
            "inventory_links":[e for e in case["events"] if e["kind"]=="diagnostic_inventory"],
            "repair_verified":False,"note":"Inspection documentation only; completed checks are not certification."}

def load(path):
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>MAX_BYTES:raise ValueError("Invalid case file")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def save(path,case):
    p=Path(path);validate(case)
    if p.suffix.lower()!=".json":raise ValueError("Use JSON case file")
    raw=json.dumps(case,ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if len(raw.encode("utf-8"))>MAX_BYTES:raise ValueError("Case too large")
    with p.open("x",encoding="utf-8") as f:f.write(raw)
    return p

def protocol_scope(report):
    rows=report.get("transactions")
    if not isinstance(rows,list) or not rows:raise ValueError("Missing transaction evidence")
    scopes={(r.get("protocol"),r.get("target")) for r in rows}
    if len(scopes)!=1:raise ValueError("Mixed protocol or target")
    p,t=next(iter(scopes))
    if p is None:
        p={"can_import":"can_import","kwp_import":"kwp_import","live_recording":"legacy_can_live"}[report["source"]]
    return p,t

def compare(before,after,*,conditions_confirmed=False,conditions_note=""):
    if conditions_confirmed is not True:raise ValueError("Explicit comparable operating conditions required")
    note=text(conditions_note,"operating conditions")
    if before==after:raise ValueError("Select two distinct reports")
    if protocol_scope(before)!=protocol_scope(after):raise ValueError("Different protocol or physical target")
    codes=compare_codes(before,after)
    def channels(report):
        result={}
        for s in report["measurements"]:
            k=(s["channel"],s["unit"],s["axis"])
            if k in result:raise ValueError("Duplicate measurement channel")
            result[k]=s
        return result
    a,b=channels(before),channels(after)
    compared=[];excluded=[]
    for k in sorted(a.keys()|b.keys()):
        if k not in a or k not in b:
            excluded.append({"channel":k[0],"unit":k[1],"reason":"missing_channel"});continue
        x,y=a[k],b[k]
        if any(type(s.get("samples")) is not int or s["samples"]<1 or s.get("missing")!=0 or
               any(type(s.get(n)) not in (int,float) or not math.isfinite(s[n]) for n in ("min","max","mean"))
               for s in (x,y)):
            excluded.append({"channel":k[0],"unit":k[1],"reason":"missing_or_invalid_samples"});continue
        compared.append({"channel":k[0],"unit":k[1],"before":{n:x[n] for n in ("samples","min","max","mean")},
                         "after":{n:y[n] for n in ("samples","min","max","mean")},
                         "mean_delta":y["mean"]-x["mean"]})
    return {"conditions_note":note,"protocol_scope":protocol_scope(before),"dtc_comparison":codes,
            "measurements":compared,"not_comparable":excluded,"repair_verified":False,
            "note":"Descriptive comparison only; conditions manually asserted, no automatic repair verdict."}
