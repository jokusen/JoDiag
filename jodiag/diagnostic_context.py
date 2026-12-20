"""Read-only cross-source overview and historical vehicle associations.

No historical report creates an enrolled VIN or an executable ECU profile.
The local fleet and explicit VIN registry are the authority for assignments.
"""
from collections import defaultdict, Counter
import json
from pathlib import Path
import hashlib
from . import diagnostic_store, fleet, vin_links, auto_vehicle, ecu_catalog, address_review
from .fleet import default_path

def _labels(reports):
    return [{"field":k,"value":v} for k,v in sorted({
        (f["title"],f["value"]) for r in reports for f in r.get("vehicle_fields",[])
        if f["title"].strip().casefold() in ("marke","hersteller","modell","fahrzeugmodell","model","fahrzeugtyp")
    })]

def assignments(vehicles,registry,*,p=None):
    """Resolve existing confirmed links, not identities claimed by a report."""
    by_id={v["id"]:v for v in vehicles}
    by_vin=defaultdict(set);by_vehicle=defaultdict(set)
    for v in vehicles:
        vin=v.get("vin")
        if isinstance(vin,str) and auto_vehicle.valid_vin(vin):
            by_vin[vin].add(v["id"]);by_vehicle[v["id"]].add(vin)
    for vin,ids in registry.items():
        for ident in ids:
            by_vin[vin].add(ident);by_vehicle[ident].add(vin)
    groups=defaultdict(list);missing=[]
    with diagnostic_store.connection(p,readonly=True) as db:
        for row in db.execute("SELECT sha,vehicle_key,payload FROM reports ORDER BY sha"):
            r=json.loads(row["payload"])
            if row["vehicle_key"] is None:missing.append(r)
            else:groups[row["vehicle_key"]].append(r)
    result=[]
    for key,reports in sorted(groups.items()):
        vins={r.get("vin") for r in reports};vin=next(iter(vins)) if len(vins)==1 else None
        consistent=bool(vin and auto_vehicle.valid_vin(vin) and all(
            diagnostic_store.fingerprint([r["brand_raw"],vin])==key for r in reports))
        ids=sorted(by_vin.get(vin,set())) if consistent else []
        status="unassigned_historical_group";assigned=None
        if not consistent:status="group_conflict"
        elif len(ids)>1 or any(len(by_vehicle[i])!=1 for i in ids):status="local_registry_conflict"
        elif len(ids)==1:
            if ids[0] not in by_id:status="local_vehicle_missing"
            elif any(r.get("filename_vin_consistent") is not True or r.get("count_matches") is not True for r in reports):
                status="historical_consistency_review"
            else:status="matched_existing_local_identity";assigned=ids[0]
        result.append({"group_key":key,"status":status,"local_vehicle_id":assigned,
                       "local_vehicle_name":by_id[assigned]["name"] if assigned else None,
                       "historical_labels":_labels(reports),"report_count":len(reports),
                       "source_hashes":[r["source_sha256"] for r in reports],
                       "vehicle_identity_verified_live":False,"automatic_enrollment":False})
    return {"schema":"jodiag.historical_assignments.v1","groups":result,
            "matched_reports":sum(r["report_count"] for r in result if r["local_vehicle_id"]),
            "unassigned_reports":sum(r["report_count"] for r in result if not r["local_vehicle_id"]),
            "reports_without_vin":len(missing),"without_vin_source_hashes":[r["source_sha256"] for r in missing],
            "matched_groups":sum(r["local_vehicle_id"] is not None for r in result),
            "vehicle_requests_sent":0,"automatic_enrollment":False}

def local_assignments(p=None):
    return assignments(fleet.load_fleet(),vin_links.load(),p=p)

def reference_overview(folder=None):
    """Re-open exact pinned public source files. Never trust a cached review."""
    folder=Path(folder) if folder is not None else default_path().parent/"reference-sources"
    candidates={}
    if folder.is_dir():
        for p in sorted(folder.iterdir()):
            if p.is_file() and not p.is_symlink() and p.suffix.lower() in (".csv",".json") and p.stat().st_size<=ecu_catalog.MAX_BYTES:
                h=hashlib.sha256(p.read_bytes()).hexdigest()
                candidates.setdefault(h,[]).append(p)
    rows=[]
    for ref in ecu_catalog.references():
        row={**ref,"status":"local_source_missing","entry_count":0,"automatic_reads_authorized":False}
        files=candidates.get(ref["sha256"],[])
        if files:
            try:
                cat=ecu_catalog.load_reference(files[0],ref["id"])
                special=address_review.summarize(cat.get("unresolved_address_metadata",[]))
                row.update(status="pinned_source_parsed" if cat["entries"] else "pinned_source_no_supported_pairs",entry_count=len(cat["entries"]),
                           special_address_counts=special["counts"],
                           unresolved_count=len(cat.get("unresolved_address_metadata",[])),
                           source_files=[f.name for f in files],skipped=cat["skipped"])
            except (ValueError,OSError) as exc:row.update(status="source_review_required",error=str(exc))
        rows.append(row)
    return rows

def overview(*,p=None,folder=None):
    result={"schema":"jodiag.cross_source_context.v1","references":reference_overview(folder),
            "historical_store":None,"vehicle_assignments":None,"vehicle_requests_sent":0,
            "automatic_reads_authorized":False,"write_authorized":False}
    target=Path(p) if p is not None else diagnostic_store.path()
    if target.is_file():
        result["historical_store"]=diagnostic_store.summary(target)
        result["vehicle_assignments"]=local_assignments(target)
    return result
