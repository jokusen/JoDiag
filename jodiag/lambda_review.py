"""Role-aware descriptive review, not a sensor/catalyst pass-fail classifier."""
import math
from .telemetry import obd_series
from .knowledge import context as operating_context

REFERENCES={
    "general_zirconia":{"source":"https://www.hella.com/techworld/de/technik/sensoren-und-aktuatoren/lambdasonde-pruefen/",
                        "front_v":[.1,.9],"frequency_hz":[.5,4],
                        "conditions":"Warm zirconia switching sensor, about 2500 rpm, active regulation; scope measurement."},
    "renault_5nr_candidate":{"source":"https://studylib.es/doc/9558480/kangoo-clio2-engines-workshop-manual",
                            "section":"17-21 to 17-23, D4D/D4F",
                            "front_lean_mv":[20,50],"front_rich_mv":[840,70],"front_usual_span_mv":500,
                            "rear_steady_mv":[600,100],"rear_exception":"D4F/712 with EOBD excluded from this rear-voltage specification",
                            "scope":"Candidate only; exact variant not verified."}}
def review(transactions,ecu,*,roles_confirmed=False):
    if not isinstance(ecu,str) or not ecu:raise ValueError("Select ECU")
    if type(roles_confirmed) is not bool:raise ValueError("Explicit role confirmation")
    series=obd_series(transactions)
    channels={}
    for s in series:
        if s.label not in (ecu+" / O2-Sensorsignal 1",ecu+" / O2-Sensorsignal 2") or s.unit!="V":continue
        vals=[v for _,v in s.points if v is not None]
        if not vals:continue
        times=[x for x,v in s.points if v is not None]
        elapsed=s.axis=="Zeit seit Sitzungsbeginn [s]"
        intervals=[b-a for a,b in zip(times,times[1:])]
        channels[s.label[-1]]={"samples":len(vals),"min_v":min(vals),"max_v":max(vals),"span_v":round(max(vals)-min(vals),6),
                              "max_gap_s":max(intervals) if elapsed and intervals else None,
                              "missing":len(s.points)-len(vals)}
    if not channels:raise ValueError("No matching O2 channels")
    # Role mapping is an explicit user assertion, not inferred from PID numbers.
    if roles_confirmed:
        if "1" in channels:channels["1"]["role"]="Regelsonde vor Kat"
        if "2" in channels:channels["2"]["role"]="Monitorsonde hinter Kat"
    context={}
    for s in series:
        if s.label in (ecu+" / Motordrehzahl",ecu+" / Kühlmitteltemperatur"):
            v=[y for _,y in s.points if y is not None]
            if v:context[s.label]={"min":min(v),"max":max(v),"unit":s.unit}
    return {"ecu":ecu,"channels":channels,"context":context,"roles_confirmed":roles_confirmed,
            "operating_context":operating_context(transactions,ecu),
            "references":REFERENCES,"assessment":"descriptive_only",
            "notes":["Steady rear signal can be expected with effective oxygen storage; no standalone fault criterion.",
                     "Warm engine, active closed loop, appropriate load and known sensor type required.",
                     "Sparse OBD samples cannot establish switching frequency or response time; use oscilloscope.",
                     "No component or catalyst verdict; candidate Renault values are not applied as limits."]}
