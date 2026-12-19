"""Offline next-step summary: evidence gaps, not automatically proven faults."""
from .inspection_plan import build as inspection
from .knowledge import catalog

def build(rows):
    p=inspection(rows)
    steps=[]
    for e in p["ecus"]:
        steps.append({"ecu":e["ecu"],"step":"Ausstehende unterstützte Messwerte","parameters":e["readable_not_observed"],"state":"open" if e["readable_not_observed"] else "no_gap_in_supported_subset"})
        for topic in e["topics"]:
            steps.append({"ecu":e["ecu"],"step":topic["title"],"conditions":topic["conditions"],"checks":topic["checks"],"state":"manual_review"})
    return {"diagnostic_notes":p["diagnostic_notes"],"steps":steps,"vehicle_requests_sent":0,"automatic_execution":False,
            "note":"Nur dokumentierte OBD-Teilabdeckung. Fehlende Daten sind kein Defekt; Reparaturnachweis bleibt offen."}
