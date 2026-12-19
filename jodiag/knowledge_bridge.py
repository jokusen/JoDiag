"""Advisory context for the diagnostic assistant, separate from evidence."""
from . import knowledge_store as k

TOPICS={"motor_trim":("fuel_control","air_path","fuel_supply","lambda"),
        "motor_temp":("coolant","intake_temp","electrical"),
        "ev_charge":("ev","electrical"),"ev_cell":("ev",),
        "rdks":("rdks","reifendruck"),
        "audio_amplifier":("endstufe","amplifier","schutzschaltung","netzteil","messpunkt")}

def context(index,model,*,scope=None,include_general=False,kind="recorded"):
    if model not in TOPICS:raise ValueError("Unknown diagnostic topic")
    found={}
    for term in TOPICS[model]:
        for e in k.search(index,term,kind=kind,scope=scope,include_general=include_general)["matches"]:
            found[e["id"]]=e
    return {"schema":"jodiag.knowledge_context.v1","model":model,"kind":kind,
            "references":list(found.values()),"evidence_added":False,"automatic_execution":False,
            "repair_verified":False,"note":"Advisory reading only. References, even reviewed ones, never count as observations or change hypothesis scores."}

def attach(review,index,*,scope=None,include_general=False):
    if review.get("schema")!="jodiag.hypothesis_review.v1" or review.get("kind")!="simulation":
        raise ValueError("Expected simulation hypothesis review")
    return {**review,"reading_context":context(index,review["model"],scope=scope,include_general=include_general,kind="simulation")}
