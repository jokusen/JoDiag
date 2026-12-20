"""Conservative one-shot local inventory reconciliation, no VIN enrollment."""
from pathlib import Path
import hashlib,json,os,tempfile
from . import fleet,auto_vehicle

def digest(raw):return hashlib.sha256(raw).hexdigest()

def merge(primary,secondary):
    a=fleet.validate(primary);b=fleet.validate(secondary)
    rows={r["id"]:dict(r) for r in a};decisions=[];conflicts=[]
    for r in b:
        ident=r["id"]
        if ident not in rows:
            rows[ident]=dict(r);continue
        dst=rows[ident]
        for k,v in r.items():
            old=dst.get(k)
            if old==v or v is None or v=="":continue
            if old is None or old=="":dst[k]=v;continue
            if k=="backends":
                dst[k]=sorted(set(old)|set(v))
            elif k=="confidence":
                rank=["unconfirmed","partial","confirmed"]
                dst[k]=min((old,v),key=rank.index)
                decisions.append({"vehicle":ident,"field":k,"rule":"retain_lower_confidence"})
            elif k=="name" and isinstance(old,str) and isinstance(v,str) and (old.casefold().startswith(v.casefold()+" ") or v.casefold().startswith(old.casefold()+" ")):
                dst[k]=max((old,v),key=len)
                decisions.append({"vehicle":ident,"field":k,"rule":"retain_more_specific_name"})
            else:conflicts.append({"vehicle":ident,"field":k})
    result={"schema":"jodiag.fleet.v1","vehicles":list(rows.values())}
    fleet.validate(result)
    vins={}
    for row in result["vehicles"]:
        vin=row.get("vin")
        if vin:
            if not isinstance(vin,str) or not auto_vehicle.valid_vin(vin) or vin in vins:
                conflicts.append({"vehicle":row["id"],"field":"vin"})
            else:vins[vin]=row["id"]
    return {"fleet":result,"decisions":decisions,"conflicts":conflicts,
            "status":"conflict" if conflicts else "ready",
            "vehicle_count":len(rows),"automatic_enrollment":False}

def merge_links(a,b,vehicles):
    """Union only existing confirmed registry links, rejecting collisions."""
    ids={v["id"] for v in fleet.validate(vehicles)}
    by_vin={};by_id={}
    for source in (a,b):
        for vin,targets in source.items():
            if not auto_vehicle.valid_vin(vin) or not isinstance(targets,list) or len(targets)!=1 or targets[0] not in ids:
                raise ValueError("Invalid existing FIN link")
            ident=targets[0]
            if vin in by_vin and by_vin[vin]!=targets or ident in by_id and by_id[ident]!=vin:
                raise ValueError("Conflicting existing FIN links")
            by_vin[vin]=targets;by_id[ident]=vin
    for v in vehicles["vehicles"]:
        vin=v.get("vin")
        if vin and (vin in by_vin and by_vin[vin]!=[v["id"]] or v["id"] in by_id and by_id[v["id"]]!=vin):
            raise ValueError("Fleet FIN conflicts with existing registry")
    return by_vin

def apply(path,value,expected_sha,backup_path):
    """Replace only the exact reviewed input, retain exclusive original backup."""
    p=Path(path);backup=Path(backup_path)
    raw=p.read_bytes() if p.exists() else None
    if (digest(raw) if raw is not None else None)!=expected_sha:
        raise ValueError("Source changed after review")
    if raw is not None:
        backup.parent.mkdir(parents=True,exist_ok=True)
        with backup.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
    encoded=(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode()
    fd,temp=tempfile.mkstemp(prefix=".fleet-merge-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(encoded);f.flush();os.fsync(f.fileno())
        os.replace(temp,p)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    if p.read_bytes()!=encoded:raise ValueError("Replacement verification failed")
    return digest(encoded)
