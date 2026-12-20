"""Variant-scoped review plan; never an executable scan."""
from . import project_inventory

def build(paths,project,*,observed=()):
    if not isinstance(observed,(list,tuple)) or len(observed)>256:raise ValueError("Bounded observed ECU list required")
    if any(not isinstance(a,str) or len(a)!=2 or any(x not in "0123456789ABCDEF" for x in a) for a in observed):raise ValueError("Explicit logical addresses required")
    inventory=project_inventory.build(paths,project,[{"address":x} for x in observed])
    rows=[]
    for group in inventory["groups"]:
        rows.append({"group":group["group"],"address":group["address"],"protocols":group["protocols"],
                     "candidate_count":group["candidate_count"],"observed_address":group["address_observed"],
                     "status":"identity_review_required" if group["address_observed"] else "not_observed",
                     "definitions":group["candidates"],"identity_verified":False})
    rows.sort(key=lambda r:(not r["observed_address"],r["group"],r["address"]))
    return {"schema":"jodiag.variant_review_plan.v1","project":project,"sources":inventory["sources"],
            "candidates":rows,"unmapped_observed_addresses":inventory["observed_without_index_address"],
            "vehicle_requests_sent":0,"automatic_execution":False,
            "note":"Nur lokale Projektkandidaten. Nicht beobachtet bedeutet nicht fehlend. Keine automatische Adress- oder Protokollauswahl."}
