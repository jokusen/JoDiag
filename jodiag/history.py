"""Private report history; no inferred repair success from absent observations."""
import json
from pathlib import Path
import re
from datetime import datetime
from .dtc_info import explain

def read(path, vehicle_id):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>32*1024*1024:
        raise ValueError("Invalid history report file")
    r=json.loads(p.read_text(encoding="utf-8"))
    if r.get("schema")!="jodiag.report.v1" or r.get("vehicle",{}).get("id")!=vehicle_id:
        raise ValueError("Report schema or vehicle mismatch")
    date=datetime.fromisoformat(r["created_utc"])
    if date.utcoffset() is None:raise ValueError("Report date requires timezone")
    if not isinstance(r.get("dtc_observations"),list) or not isinstance(r.get("measurements"),list):
        raise ValueError("Invalid report contents")
    return r

def list_reports(root,vehicle_id):
    if not isinstance(vehicle_id,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",vehicle_id):
        raise ValueError("Invalid vehicle ID")
    root=Path(root).resolve();folder=root/vehicle_id
    if folder.is_symlink():raise ValueError("Unexpected history symlink")
    items=[];errors=[]
    for p in sorted(folder.glob("*.json")):
        if len(items)+len(errors)>=1000:raise ValueError("Too many reports")
        try:
            r=read(p,vehicle_id)
            items.append({"file":p.name,"created_utc":r["created_utc"],"source":r["source"],
                          "dtc_observations":len(r["dtc_observations"]),"channels":len(r["measurements"])})
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            errors.append(p.name)
    items.sort(key=lambda i:datetime.fromisoformat(i["created_utc"]),reverse=True)
    return {"reports":items,"invalid_files":errors}

def observed(report):
    result={};invalid=set()
    for row in report["dtc_observations"]:
        ecu=row.get("ecu")
        if not isinstance(ecu,str):continue
        if row.get("status")!="ok" or not isinstance(row.get("codes"),list):
            invalid.add(ecu);continue
        codes={explain(c["code"])["code"] for c in row["codes"]}
        if ecu in result and result[ecu]!=codes:invalid.add(ecu)
        result[ecu]=codes
    return {k:v for k,v in result.items() if k not in invalid}

def compare(before,after):
    if before["vehicle"]["id"]!=after["vehicle"]["id"] or before["source"]!=after["source"]:
        raise ValueError("Only reports for same vehicle and source type")
    if datetime.fromisoformat(before["created_utc"])>datetime.fromisoformat(after["created_utc"]):
        raise ValueError("Wrong chronological report order")
    a,b=observed(before),observed(after)
    return {"compared_ecus":[{"ecu":ecu,"both":sorted(a[ecu]&b[ecu]),
                "only_before":sorted(a[ecu]-b[ecu]),"only_after":sorted(b[ecu]-a[ecu])}
               for ecu in sorted(a.keys()&b.keys())],
            "not_comparable":sorted(a.keys()^b.keys()),
            "note":"Only observed stored codes; absent code does not establish repair success."}
