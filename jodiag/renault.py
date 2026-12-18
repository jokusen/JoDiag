"""Offline project-specific DDT inventory; no executable request extraction."""
from .database import load
from .catalog import inspect

def inventory(paths, project):
    if not isinstance(project,str) or not project.strip() or not paths:
        raise ValueError("Select project and local DDT indexes")
    result=[]
    for path in paths:
        meta=inspect(path)
        root=load(path)
        groups={}
        for f in root.findall("Function"):
            name=f.get("Name") or "(unbenannt)"
            for t in f.findall("Target"):
                if not any(p.tag.casefold()==project.casefold() for p in t.findall("Projects/*")):
                    continue
                groups.setdefault(name,[]).append({"definition":t.get("href"),
                    "protocol":t.findtext("Protocol"),
                    "identifier_count":len(t.findall("AutoIdents/AutoIdent"))})
        result.append({"source":meta["name"],"sha256":meta["sha256"],
                       "groups":groups,"candidate_count":sum(map(len,groups.values()))})
    return {"project":project,"sources":result,"vehicle_connection":False,
            "note":"Project candidates are not installed ECU inventory or verified compatibility."}
