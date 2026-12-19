"""Local version-specific OEM definitions; never override generic glossary."""
import json
from pathlib import Path
import re

FIELDS=("manufacturer","variant","ecu","revision")
def scope_key(scope):
    if not isinstance(scope,dict) or any(not isinstance(scope.get(k),str) or not scope[k].strip() or len(scope[k])>200 for k in FIELDS):
        raise ValueError("Exact OEM scope required")
    return tuple(scope[k].strip().casefold() for k in FIELDS)

def load(path):
    p=Path(path)
    if p.stat().st_size>8*1024*1024:raise ValueError("OEM catalog too large")
    d=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(d,dict) or d.get("schema")!="jodiag.oem_dtc.v1":raise ValueError("Unknown OEM catalog schema")
    scope_key(d.get("scope"))
    if not isinstance(d.get("source"),str) or not d["source"].strip():raise ValueError("Source required")
    entries=d.get("entries")
    if not isinstance(entries,list) or not 1<=len(entries)<=20000:raise ValueError("Invalid OEM entries")
    seen=set()
    for row in entries:
        if not isinstance(row,dict):raise ValueError("Invalid OEM entry")
        c=row.get("code")
        if not isinstance(c,str) or not re.fullmatch(r"(?:[PCBU][0-3][0-9A-F]{3}|[0-9A-F]{6}|DF[0-9]{3,4})",c) or c in seen:
            raise ValueError("Invalid or duplicate OEM code")
        if not isinstance(row.get("meaning"),str) or not row["meaning"].strip() or len(row["meaning"])>2000:
            raise ValueError("Missing or oversized meaning")
        seen.add(c)
    return d

def lookup(catalog,scope,code):
    if scope_key(scope)!=scope_key(catalog["scope"]):
        return {"code":code,"status":"scope_mismatch"}
    hit=next((x for x in catalog["entries"] if x["code"]==code),None)
    return {"code":code,"status":"source_definition" if hit else "unknown",
            "meaning":hit["meaning"] if hit else None,"source":catalog["source"],
            "scope":catalog["scope"],"verified":False}
