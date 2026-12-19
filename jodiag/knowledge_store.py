"""Private, versioned diagnostic knowledge index. No automatic diagnosis.

Source identity, applicability and review status remain independent.
References point to documents, never execute embedded content.
"""
import hashlib
import json
import re
from pathlib import Path
from copy import deepcopy
from . import knowledge, ecu_catalog, oem_dtc, workshop

SCHEMA="jodiag.knowledge_index.v1"
MAX_BYTES=8*1024*1024
KINDS={"general_reference","manufacturer_reference","workshop_observation","simulation","data_catalog"}
STATES={"unreviewed","reviewed_reference","withdrawn"}

def text(v,n=2000):
    if not isinstance(v,str) or not v.strip() or len(v)>n or any(ord(c)<32 and c not in "\n\t" for c in v):
        raise ValueError("Invalid knowledge text")
    return v.strip()

def digest(raw):return hashlib.sha256(raw).hexdigest()

def canonical(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

def source_file(path,locator,license_note):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024*1024:
        raise ValueError("Select bounded local document")
    h=hashlib.sha256()
    with p.open("rb") as f:
        total=0
        for chunk in iter(lambda:f.read(1024*1024),b""):
            total+=len(chunk)
            if total>64*1024*1024:raise ValueError("Document too large")
            h.update(chunk)
    return {"type":"local_file","reference":p.name,"locator":text(locator),"sha256":h.hexdigest(),
            "license_note":text(license_note),"revision":"local fingerprint"}

def source_url(url,locator,license_note,revision="not pinned",sha256=None):
    if not isinstance(url,str) or not re.fullmatch(r"https://[^\s]+",url) or len(url)>2000:raise ValueError("HTTPS source required")
    return {"type":"url","reference":url,"locator":text(locator),"sha256":sha256,
            "license_note":text(license_note),"revision":text(revision)}

def scope_exact(scope):
    if not isinstance(scope,dict) or set(scope)!=set(oem_dtc.FIELDS):raise ValueError("Exact scope fields required")
    oem_dtc.scope_key(scope)
    if any(v.strip().casefold() in ("unknown","unbekannt","*","any","?") for v in scope.values()):
        raise ValueError("Unknown scope must not be presented as exact")
    return {"type":"exact","value":dict(scope)}

def scope_general(description):return {"type":"general","value":text(description)}

def entry(ident,kind,title,scope,summary,conditions,checks,sources,tags=()):
    return validate_entry({"id":ident,"revision":1,"previous_sha256":None,"kind":kind,
            "title":title,"scope":scope,"summary":summary,"conditions":list(conditions),"checks":list(checks),
            "sources":list(sources),"tags":list(tags),"review_status":"unreviewed","review_note":None})

def valid_hash(v):return isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v) is not None

def validate_entry(e):
    keys={"id","revision","previous_sha256","kind","title","scope","summary","conditions","checks","sources","tags","review_status","review_note"}
    if not isinstance(e,dict) or set(e)!=keys or not isinstance(e["id"],str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,95}",e["id"]):
        raise ValueError("Invalid entry")
    if type(e["revision"]) is not int or not 1<=e["revision"]<=1000 or (e["revision"]==1 and e["previous_sha256"] is not None) or (e["revision"]>1 and not valid_hash(e["previous_sha256"])):
        raise ValueError("Invalid revision")
    if e["kind"] not in KINDS or e["review_status"] not in STATES:raise ValueError("Unknown provenance or review state")
    if e["review_status"]=="unreviewed":
        if e["review_note"] is not None:raise ValueError("Unreviewed entry cannot have review note")
    else:text(e["review_note"])
    if e["review_status"]=="reviewed_reference" and e["kind"] in ("simulation","workshop_observation"):
        raise ValueError("Observation or simulation cannot become reference by review")
    for k in ("title","summary"):text(e[k])
    s=e["scope"]
    if not isinstance(s,dict) or set(s)!={"type","value"}:raise ValueError("Invalid scope")
    if s["type"]=="exact":scope_exact(s["value"])
    elif s["type"]=="general":scope_general(s["value"])
    else:raise ValueError("Invalid scope type")
    if e["kind"]=="manufacturer_reference" and s["type"]!="exact":raise ValueError("Manufacturer claim requires exact scope")
    for k in ("conditions","checks","tags"):
        if not isinstance(e[k],list) or len(e[k])>32:raise ValueError("Invalid list")
        for v in e[k]:text(v,2000 if k!="tags" else 80)
    if not isinstance(e["sources"],list) or not 1<=len(e["sources"])<=16:raise ValueError("Source required")
    for src in e["sources"]:
        if not isinstance(src,dict) or set(src)!={"type","reference","locator","sha256","license_note","revision"}:raise ValueError("Invalid source")
        for k in ("reference","locator","license_note","revision"):text(src[k])
        if src["type"]=="local_file":
            if Path(src["reference"]).name!=src["reference"] or "/" in src["reference"] or "\\" in src["reference"] or not valid_hash(src["sha256"]):raise ValueError("Invalid local reference")
        elif src["type"]=="url":
            if not re.fullmatch(r"https://[^\s]+",src["reference"]) or src["sha256"] is not None and not valid_hash(src["sha256"]):raise ValueError("Invalid URL reference")
        else:raise ValueError("Unknown source type")
    return e

def validate(d):
    if not isinstance(d,dict) or set(d)!={"schema","entries"} or d["schema"]!=SCHEMA or not isinstance(d["entries"],list) or len(d["entries"])>5000:
        raise ValueError("Invalid knowledge index")
    latest={}
    for e in d["entries"]:
        validate_entry(e)
        old=latest.get(e["id"])
        if old is None:
            if e["revision"]!=1:raise ValueError("Missing initial revision")
        elif e["revision"]!=old["revision"]+1 or e["previous_sha256"]!=digest(canonical(old)) or e["kind"]!=old["kind"] or e["scope"]!=old["scope"]:
            raise ValueError("Invalid revision chain or changed provenance/scope")
        latest[e["id"]]=e
    return d

def load(path):
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>MAX_BYTES:raise ValueError("Invalid index file")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def save(path,d):
    p=Path(path);raw=canonical(validate(d))
    if p.suffix.lower()!=".json" or len(raw)>MAX_BYTES:raise ValueError("Invalid destination or size")
    with p.open("xb") as f:f.write(raw)
    return p

def append(d,e):
    validate(d);validate_entry(e)
    return validate({"schema":SCHEMA,"entries":deepcopy(d["entries"]+[e])})

def revise(d,ident,*,status,note):
    validate(d)
    old=next((x for x in reversed(d["entries"]) if x["id"]==ident),None)
    if old is None:raise ValueError("Unknown entry")
    if old["review_status"]=="withdrawn":raise ValueError("Withdrawn reference cannot be reactivated; create new entry")
    if status not in ("reviewed_reference","withdrawn"):raise ValueError("Explicit review decision required")
    e={**deepcopy(old),"revision":old["revision"]+1,"previous_sha256":digest(canonical(old)),
       "review_status":status,"review_note":text(note)}
    return append(d,e)

def seed():
    d={"schema":SCHEMA,"entries":[]}
    for c in knowledge.catalog():
        d=append(d,entry("general-"+c["id"],"general_reference",c["title"],scope_general(c["scope"]),
            c["normal"],c["conditions"],c["checks"],
            [source_url(u,"Existing JoDiag card "+c["id"],"External reference; content rights not assumed") for u in c["sources"]], [c["id"]]))
    for r in ecu_catalog.references():
        d=append(d,entry("catalog-"+r["id"],"data_catalog",r["id"],scope_general(r["scope"]),
            "Pinned external diagnostic data source; compatibility and interpretation require independent review.",
            ["Source version and hash must match","Vehicle and ECU variant unconfirmed"],["Review imported metadata"],
            [source_url(r["origin"],"Pinned data file",r["license_note"],r["revision"],r["sha256"])],["ecu","catalog"]))
    return d

def from_case(path,ident,scope):
    # Link only the selected case, not VIN, vehicle name or private notes.
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>workshop.MAX_BYTES:raise ValueError("Invalid workshop case")
    raw=p.read_bytes()
    if len(raw)>workshop.MAX_BYTES:raise ValueError("Case too large")
    c=workshop.validate(json.loads(raw.decode("utf-8-sig")))
    src={"type":"local_file","reference":p.name,"locator":"Workshop case "+c["case_id"],
         "sha256":digest(raw),"license_note":"Private user-owned record; no redistribution","revision":"local fingerprint"}
    st=workshop.status(c)
    return entry(ident,"workshop_observation","Werkstattbeobachtung",scope,
                 "Manually associated workshop case; findings remain private and unverified.",
                 ["Verify exact vehicle and test conditions"],["Review original observations and compare before/after evidence"],
                 [src],["workshop"]+list(c["topics"])),{"report_links":len(st["report_links"]),"repair_entries":st["repair_entries"],"repair_verified":False}

def search(d,query,*,kind,scope=None,include_general=False):
    validate(d)
    if kind not in ("recorded","simulation"):raise ValueError("Explicit evidence context required")
    if scope is not None:scope_exact(scope)
    terms=text(query,256).casefold().split()
    latest={e["id"]:e for e in d["entries"]}
    hits=[]
    for e in latest.values():
        if e["review_status"]=="withdrawn" or (e["kind"]=="simulation")!=(kind=="simulation"):continue
        s=e["scope"]
        if s["type"]=="exact":
            if scope is None or oem_dtc.scope_key(s["value"])!=oem_dtc.scope_key(scope):continue
            applicability="exact_scope_user_asserted"
        else:
            if not include_general:continue
            applicability="general_context_only"
        hay=" ".join([e["title"],e["summary"],*e["tags"],*e["conditions"],*e["checks"]]).casefold()
        if all(t in hay for t in terms):
            hits.append({**deepcopy(e),"applicability":applicability,"identity_verified":False,"automatic_execution":False})
    hits.sort(key=lambda e:(e["applicability"]!="exact_scope_user_asserted",e["review_status"]!="reviewed_reference",e["id"]))
    return {"schema":"jodiag.knowledge_search.v1","kind":kind,"matches":hits,"vehicle_requests_sent":0,
            "repair_verified":False,"note":"References and manual observations only. Review status is user assertion, not verified compatibility or repair."}

def check_document(src,path):
    if src.get("type")!="local_file":raise ValueError("Local file reference required")
    current=source_file(path,src["locator"],src["license_note"])
    return {"sha256_matches":current["sha256"]==src["sha256"],"filename_matches":current["reference"]==src["reference"],
            "content_reviewed":False}
