"""Private archive history and explicitly operator-confirmed wheel mapping."""
import hashlib,json,re
from pathlib import Path
from datetime import datetime,timezone
from collections import defaultdict
from . import rdks,rdks_archive
POSITIONS=("VL","VR","HL","HR")

def history(paths):
    if not 1<=len(paths)<=64:raise ValueError("Select 1–64 archives")
    groups=defaultdict(list);seen=set();errors=[];total=0;observations=0
    for p in map(Path,paths):
        try:
            if p.is_symlink() or p.stat().st_size>rdks_archive.MAX_BYTES:raise ValueError("Invalid archive")
            total+=p.stat().st_size
            if total>64*1024*1024:raise ValueError("Archive selection too large")
            raw=p.read_bytes();sha=hashlib.sha256(raw).hexdigest()
            if sha in seen:continue
            records=rdks_archive.load(p)
            if p.read_bytes()!=raw:raise ValueError("Archive changed")
            local=[]
            for i,r in enumerate(records):
                if not isinstance(r,dict):raise ValueError("Invalid archive entry")
                if r.get("kind")=="rx_snapshot":
                    stamp=datetime.fromisoformat(r["observed_at"])
                    if stamp.utcoffset() is None:raise ValueError("Timestamp must have timezone")
                    messages=r.get("data",{}).get("receiver",{}).get("tpms_messages",[])
                    if not isinstance(messages,list) or len(messages)>4096:raise ValueError("Invalid receiver ring")
                    kind="ring_appearance";when=stamp.astimezone(timezone.utc).isoformat()
                else:messages=[r];kind="standalone_decoded";when=None
                for j,m in enumerate(messages):
                    if not isinstance(m,dict):continue
                    try:s=rdks.sample(m)
                    except ValueError:continue
                    local.append((s["id"],{"source_sha256":sha,"index":i,"entry":j,"kind":kind,"observed_utc":when,"pressure_kpa":s["pressure_kPa"],"temperature_c":s["temperature_C"],"rssi":s["rssi"]}))
                    if observations+len(local)>100000:raise ValueError("Too many decoded observations")
            observations+=len(local)
            for ident,row in local:groups[ident].append(row)
            seen.add(sha)
        except (ValueError,OSError,KeyError,AttributeError,TypeError) as exc:errors.append({"file":p.name,"error":str(exc)})
    sensors=[]
    for ident,rows in sorted(groups.items()):
        times=sorted(r["observed_utc"] for r in rows if r["observed_utc"])
        sensors.append({"id":ident,"ring_appearances":sum(r["kind"]=="ring_appearance" for r in rows),
                        "standalone_samples":sum(r["kind"]=="standalone_decoded" for r in rows),"first_snapshot_utc":times[0] if times else None,"last_snapshot_utc":times[-1] if times else None,
                        "pressure_kpa_min":min(r["pressure_kpa"] for r in rows),"pressure_kpa_max":max(r["pressure_kpa"] for r in rows),"observations":rows,"position":None})
    return {"schema":"jodiag.rdks_history.v1","sensors":sensors,"source_hashes":sorted(seen),"errors":errors,"unique_rf_transmissions_verified":False,"wheel_assignment_verified":False}

def mapping(report,vehicle_id,wheel_set,assignments,*,confirmed=False,note=""):
    if report.get("schema")!="jodiag.rdks_history.v1" or confirmed is not True:raise ValueError("Manual verification required")
    if not isinstance(vehicle_id,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",vehicle_id):raise ValueError("Local vehicle ID required")
    if not isinstance(wheel_set,str) or not wheel_set.strip() or len(wheel_set)>128 or not isinstance(note,str) or not note.strip() or len(note)>2000:raise ValueError("Wheel set and verification note required")
    if not isinstance(assignments,dict) or not assignments or not set(assignments)<=set(POSITIONS):raise ValueError("Invalid wheel positions")
    values=list(assignments.values())
    if any(not isinstance(v,str) or not re.fullmatch(r"[0-9A-F]{6}",v) for v in values) or len(set(values))!=len(values):raise ValueError("Unique sensor identifiers required")
    observed={s["id"] for s in report["sensors"]}
    if not set(values)<=observed:raise ValueError("Sensor not present in selected history")
    return {"schema":"jodiag.rdks_mapping.v1","vehicle_id":vehicle_id,"wheel_set":wheel_set.strip(),"positions":assignments.copy(),"source_hashes":report["source_hashes"],"confirmed_utc":datetime.now(timezone.utc).isoformat(),"operator_note":note.strip(),"complete":set(assignments)==set(POSITIONS),"vehicle_programming_performed":False,"rf_identity_independently_verified":False}

def save(path,record):
    if record.get("schema")!="jodiag.rdks_mapping.v1":raise ValueError("Mapping required")
    p=Path(path)
    if p.suffix.lower()!=".json":raise ValueError("JSON file required")
    with p.open("x",encoding="utf-8") as f:json.dump(record,f,ensure_ascii=False,indent=2)
    return p
