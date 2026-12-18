"""Offline inspection of user-supplied DDT indexes and screen coverage."""
import hashlib
from pathlib import Path
from collections import Counter
from .database import load, MAX_INDEX, parse_xml
from .translate import key

def inspect(path):
    path=Path(path)
    root=load(path)
    if root.tag.casefold() not in ("ecus","eculist"):
        raise ValueError("Not a DDT ECU index")
    digest=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            digest.update(chunk)
    targets=root.findall("Function/Target")
    projects=Counter(p.tag for t in targets for p in t.findall("Projects/*"))
    return {"name":path.name,"sha256":digest.hexdigest(),"targets":len(targets),
            "projects":dict(sorted(projects.items())),"bytes":path.stat().st_size,
            "provenance":"user supplied; authenticity not established"}

def coverage(directory, project, translator):
    directory=Path(directory).resolve()
    root=load(directory/"eculist.xml")
    files={t.get("href") for t in root.findall("Function/Target")
           if any(p.tag.casefold()==project.casefold() for p in t.findall("Projects/*"))}
    labels=Counter(); screens=0; missing=[]
    for name in sorted(files,key=str):
        if not name or Path(name).name!=name or "\\" in name:
            raise ValueError("Unsafe ECU file reference")
        path=directory/name
        if not path.is_file():
            missing.append(name); continue
        if path.resolve().parent!=directory or path.stat().st_size>MAX_INDEX:
            raise ValueError("Unsafe ECU path or size")
        raw=path.read_bytes()
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("DTD/entity declarations not accepted")
        for e in parse_xml(raw).iter():
            tag=e.tag.rsplit("}",1)[-1]
            if tag=="Screen": screens+=1
            s=e.get("DataName") if tag=="Display" else e.get("Text") if tag=="Label" else None
            if s and s.strip() and not s.startswith("::") and any(c.isalpha() for c in s):
                labels[s]+=1
    known={s for s in labels if key(s) in translator.mapping}
    return {"project":project,"files":len(files),"missing_files":missing,"screens":screens,
            "unique_labels":len(labels),"covered_labels":len(known),
            "occurrences":sum(labels.values()),"covered_occurrences":sum(labels[s] for s in known),
            "untranslated": [(s,n) for s,n in labels.most_common() if s not in known]}
