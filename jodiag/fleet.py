"""Private local vehicle inventory; no VIN requirement or automatic diagnosis."""
import json
import re
from pathlib import Path

MAX_FLEET=1024*1024
KINDS={"car","tractor","machine","scooter","component"}
CONFIDENCE={"confirmed","partial","unconfirmed"}
BACKENDS={
    "ddt_kwp":"Renault DDT/KWP2000",
    "ddt_can":"Renault DDT/CAN",
    "obd_generic":"Generic OBD-II (verify per vehicle)",
    "manufacturer":"Manufacturer-specific diagnosis (not implemented)",
    "legacy_manual":"Legacy/manual electrical diagnosis",
    "industrial":"Industrial/tractor diagnostics (interface unverified)",
    "lpg_vendor":"Separate LPG manufacturer interface",
    "rdks":"JoRDKS decoded data",
}
def default_path():
    return Path(__file__).resolve().parents[1]/"private"/"fleet.json"

def validate(data):
    if not isinstance(data,dict) or data.get("schema")!="jodiag.fleet.v1":
        raise ValueError("Unsupported fleet schema")
    rows=data.get("vehicles")
    if not isinstance(rows,list) or len(rows)>1000:
        raise ValueError("Invalid vehicle list")
    seen=set()
    for r in rows:
        if not isinstance(r,dict):raise ValueError("Invalid vehicle")
        ident=r.get("id","")
        if not isinstance(ident,str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",ident) or ident in seen:
            raise ValueError("Invalid or duplicate vehicle ID")
        seen.add(ident)
        if r.get("kind") not in KINDS or r.get("confidence") not in CONFIDENCE:
            raise ValueError("Invalid kind or confidence")
        if not isinstance(r.get("name"),str) or not r["name"].strip():
            raise ValueError("Vehicle name required")
        year=r.get("year")
        if year is not None and (type(year)!=int or not 1880<=year<=2100):
            raise ValueError("Invalid year")
        b=r.get("backends",[])
        if not isinstance(b,list) or any(not isinstance(x,str) or x not in BACKENDS for x in b):
            raise ValueError("Unknown backend")
        for field in ("project","engine","model","notes","lpg"):
            if r.get(field) is not None and not isinstance(r[field],str):
                raise ValueError("Invalid field: "+field)
    return rows

def load_fleet(path=None):
    p=Path(path) if path is not None else default_path()
    if p.stat().st_size>MAX_FLEET:raise ValueError("Fleet file too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def describe(row):
    return {**row,"diagnostic_routes":[BACKENDS[k] for k in row.get("backends",[])],
            "automatic_vehicle_access":False}
