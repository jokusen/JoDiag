"""Offline candidate review queue. Never executes discovery or assumes installed equipment."""
def plan(inventory,observed=()):
    seen={x["address"] for x in observed}
    rows=[]
    for g in inventory["groups"]:
        address=g["address"]
        fast=[r for r in g["candidates"] if r["protocol"]=="KWP2000 FastInit MonoPoint"]
        rows.append({"group":g["group"],"address":address,"address_observed":address in seen or g["address_observed"],
                     "candidate_count":g["candidate_count"],"fastinit_candidates":len(fast),
                     "state":"previously_observed" if address in seen or g["address_observed"] else "installation_unconfirmed",
                     "next":"Confirm installed equipment and select exact local definition; manual read-only session approval required.",
                     "automatic_execution":False})
    return {"project":inventory["project"],"review_queue":rows,"vehicle_requests_sent":0,
            "note":"Not a scan recipe; no automatic address probing or session selection."}
