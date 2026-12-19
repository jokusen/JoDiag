"""Offline next-test planning from actual discovery evidence and knowledge cards."""
from .knowledge import catalog,context
from .telemetry import obd_series
from .live import READS
from .assistant import plan as diagnose

def build(rows):
    if not isinstance(rows,list) or not rows or len(rows)>10000:raise ValueError("Select recorded OBD transactions")
    discovered={}
    for t in rows:
        if t["command"]=="0100":
            for r in t["records"]:
                if r.get("status")=="ok" and "ecu" in r and isinstance(r.get("supported"),list):
                    discovered[r["ecu"]]=set(r["supported"])
    measured={}
    for t in rows:
        for r in t["records"]:
            if r.get("status")=="ok" and "ecu" in r and t["command"]!="0100":
                measured.setdefault(r["ecu"],set()).add(t["command"])
    result=[]
    for ecu,pids in sorted(discovered.items()):
        supported={"01"+p for p in pids}
        available=supported&READS
        observed=measured.get(ecu,set())
        topics=[]
        for card in catalog():
            related=set(card["pids"])&supported
            if not related:continue
            topics.append({"topic":card["id"],"title":card["title"],
                           "observed":sorted(related&observed),
                           "not_yet_observed":sorted(related&available-observed),
                           "decoder_or_live_path_missing":sorted(related-available),
                           "conditions":card["conditions"],"checks":card["checks"],"sources":card["sources"]})
        result.append({"ecu":ecu,"advertised":sorted(supported),"observed":sorted(observed),
                       "readable_not_observed":sorted(available-observed),
                       "operating_context":context(rows,ecu),"topics":topics})
    return {"ecus":result,"diagnostic_notes":diagnose(rows),
            "note":"Last successful discovery per address. Not a complete ECU inventory or proof of continuing support. Suggestions only.",
            "vehicle_requests_sent":0,"automatic_execution":False}
