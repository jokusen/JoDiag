"""User-maintained, source-scoped knowledge cards, independent of OEM databases."""
import json
from pathlib import Path
from .oem_dtc import scope_key,FIELDS

def validate(data):
    if not isinstance(data,dict) or data.get("schema")!="jodiag.knowledge.v1" or data.get("kind") not in ("simulation","source_reference"):
        raise ValueError("Explicit local knowledge schema and provenance required")
    scope_key(data.get("scope"))
    cards=data.get("cards")
    if not isinstance(cards,list) or not 1<=len(cards)<=1000:raise ValueError("Invalid card count")
    ids=set()
    for c in cards:
        if not isinstance(c,dict) or set(c)!={"id","title","expected","conditions","checks","source"}:raise ValueError("Invalid card")
        for k in ("id","title","expected","source"):
            if not isinstance(c[k],str) or not c[k].strip() or len(c[k])>2000:raise ValueError("Missing card metadata")
        if c["id"] in ids:raise ValueError("Duplicate card")
        ids.add(c["id"])
        for k in ("conditions","checks"):
            if not isinstance(c[k],list) or not 1<=len(c[k])<=32 or any(not isinstance(v,str) or not v.strip() or len(v)>2000 for v in c[k]):raise ValueError("Invalid checklist")
    return data

def load(path):
    p=Path(path)
    if p.stat().st_size>4*1024*1024:raise ValueError("Knowledge file too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def select(data,scope,*,kind):
    d=validate(data)
    if kind not in ("recorded","simulation") or (kind=="simulation")!=(d["kind"]=="simulation"):raise ValueError("Provenance mismatch")
    match=scope_key(scope)==scope_key(d["scope"])
    return {"scope":d["scope"],"status":"source_cards" if match else "scope_mismatch","cards":d["cards"] if match else [],
            "identity_verified":False,"note":"User-supplied reference, manually associated scope; not independently verified or a repair verdict."}
