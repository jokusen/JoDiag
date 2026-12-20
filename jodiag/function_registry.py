"""Offline function catalog with strict separation of source and vehicle scope."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json
from . import ecu_catalog,address_review,diagnostic_store,diagnostic_context,icarsoft_import,quality,measure_import

def build(folder,*,store=None):
    root=Path(folder)
    refs=diagnostic_context.reference_overview(root)
    groups=defaultdict(list);unresolved=[];sources=[]
    for ref in refs:
        if ref["status"] not in ("pinned_source_parsed","pinned_source_no_supported_pairs"):continue
        cat=ecu_catalog.load_reference(root/ref["source_files"][0],ref["id"])
        sources.append({k:ref[k] for k in ("id","scope","revision","sha256","license_note")})
        for row in cat["entries"]:
            key=(ref["id"],ref["scope"],row["transport"],row["request"],row["response"],"")
            groups[key].append({"source_index":row.get("source_command_index",row.get("source_line")),
                "selector":row.get("read_selector_metadata"),"signal_count":row.get("signal_count",0),
                "name":row.get("name"),"status":"reference_metadata_only"})
        for row in cat.get("unresolved_address_metadata",[]):
            special=address_review.classify(row)
            c=special["candidate"]
            if not c:
                unresolved.append({"source_id":ref["id"],"source_index":row["source_command_index"],"reason":row["reason"]});continue
            key=(ref["id"],ref["scope"],c["format"],c["request_id"],c["response_id"],c.get("request_address_byte",""))
            groups[key].append({"source_index":row["source_command_index"],"selector":row["selector_metadata"],
                "status":"address_candidate_only","address_metadata":c})
    units=[]
    for (source,scope,transport,q,a,ea),rows in sorted(groups.items()):
        units.append({"source_id":source,"scope":scope,"transport":transport,"request":q,"response":a,
            "request_address_byte":ea or None,"functions":rows,"function_count":len(rows),
            "ecu_identity_verified":False,"automatic_reads_authorized":False,"write_authorized":False})
    history=[]
    if store is not None and Path(store).is_file():
        with diagnostic_store.connection(store,readonly=True) as db:
            for r in db.execute("SELECT brand,version,system,count(*) AS observations,count(DISTINCT code) AS codes FROM observations GROUP BY brand,version,system ORDER BY brand,version,system"):
                history.append({**dict(r),"kind":"historical_observation","meaning_verified":False})
    return {"schema":"jodiag.function_registry.v1","sources":sources,"groups":units,
        "group_count":len(units),"reference_function_count":sum(x["function_count"] for x in units),
        "unresolved":unresolved,"unresolved_count":len(unresolved),"historical_systems":history,
        "vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False}

def search(registry,source_id,selector=None):
    if registry.get("schema")!="jodiag.function_registry.v1" or not isinstance(source_id,str) or not source_id:raise ValueError("Explicit source required")
    if selector is not None and (not isinstance(selector,str) or not selector):raise ValueError("Explicit selector required")
    result=[]
    for g in registry["groups"]:
        if g["source_id"]!=source_id:continue
        rows=[f for f in g["functions"] if selector is None or f["selector"]==selector.upper()]
        if rows:result.append({**g,"functions":rows,"function_count":len(rows)})
    return {"groups":result,"vehicle_requests_sent":0,"automatic_reads_authorized":False,"write_authorized":False}

def recording_review(*,store=None):
    """Automatic data-quality review, not a component fault classifier."""
    results=[]
    with diagnostic_store.connection(store,readonly=True) as db:
        for r in db.execute("SELECT sha,category,brand,payload FROM recordings WHERE schema_name='jodiag.icarsoft_stream.v1' ORDER BY sha"):
            raw=json.loads(r["payload"]);channels=[]
            for s in icarsoft_import.series(raw):
                values=[v for _,v in s.points if v is not None]
                checks=quality.inspect(s)
                channels.append({"label":s.label,"unit":s.unit,"samples":len(s.points),"missing":sum(v is None for _,v in s.points),
                    "minimum":min(values) if values else None,"maximum":max(values) if values else None,
                    "quality_observations":dict(Counter(x["kind"] for x in checks["observations"])),
                    "manufacturer_limits_applied":False})
            results.append({"sha":r["sha"],"category":r["category"],"brand_raw":r["brand"],
                "channels":channels,"frame_count":raw["frame_count"],"count_matches":raw.get("count_matches")})
    return {"schema":"jodiag.recording_quality.v1","recordings":results,"recording_count":len(results),
            "channel_count":sum(len(r["channels"]) for r in results),"fault_cause_verified":False,
            "vehicle_requests_sent":0,"note":"Data coverage and observed extrema only; no automatic component diagnosis."}

def measurement_evidence(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Measurement file too large")
    raw=p.read_bytes()
    if len(raw)>16*1024*1024:raise ValueError("Measurement file too large")
    data=measure_import.validate(json.loads(raw.decode("utf-8-sig")))
    return {"schema":"jodiag.measurement_evidence.v1","sha256":hashlib.sha256(raw).hexdigest(),
        "source_file":p.name,"analysis":measure_import.analyze(data),"hardware_access":False,
        "repair_verified":False,"calibration_independently_verified":False}
