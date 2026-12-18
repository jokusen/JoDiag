"""Batch ECU matching across multiple user-supplied DDT indexes, offline."""
from .database import load,compare
def report(sources,observations,project):
    if not project or not sources:raise ValueError("Projekt und Datenbanken erforderlich")
    if not observations:raise ValueError("Keine Steuergerätekennungen")
    roots=[(str(p),load(p)) for p in sources]
    output=[]
    for obs in observations:
        if not isinstance(obs,(list,tuple)) or len(obs)!=5:raise ValueError("Erwartet: Gruppe und vier Kennungen")
        group,*ids=obs
        if not isinstance(group,str) or not group.strip():raise ValueError("Gruppe fehlt")
        candidates=[]
        for source,root in roots:
            candidates.extend({**h,"source":source} for h in compare(root,group,ids,project))
        candidates.sort(key=lambda h:(h["exact"] and h["project_match"],h["exact"],h["project_match"],-len(h["differences"])),reverse=True)
        exact=[h for h in candidates if h["exact"] and h["project_match"]]
        output.append({"group":group,"observed":ids,"status":"exact_project_match" if exact else "unconfirmed",
                       "exact_matches":exact,"candidates":candidates[:20],
                       "write_compatibility_verified":False})
    return {"project":project,"results":output,"exact_groups":sum(x["status"]=="exact_project_match" for x in output),
            "total_groups":len(output),"note":"Identifier match only; no installation or vehicle commands."}
