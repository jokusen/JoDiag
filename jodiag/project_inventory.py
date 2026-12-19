"""Compare local project indexes with observed ECU identities, offline."""
from .database import parse_xml
from .ddt_compare import index_bytes
import hashlib
from collections import defaultdict
from pathlib import Path
import re

def build(paths,project,observed=()):
    if not isinstance(project,str) or not project.strip() or not 1<=len(paths)<=8:raise ValueError("Select project and 1–8 indexes")
    groups=defaultdict(list);seen_indexes={};sources=[]
    for p in paths:
        raw=index_bytes(p);digest=hashlib.sha256(raw).hexdigest()
        sources.append({"source":Path(p).name,"index_sha256":digest,"duplicate_of":seen_indexes.get(digest)})
        if digest in seen_indexes:continue
        seen_indexes[digest]=Path(p).name
        root=parse_xml(raw)
        for f in root.findall("Function"):
            group=f.get("Name","")
            addr=f.get("Address","")
            if not group or not re.fullmatch(r"[0-9]{1,3}",addr) or not 0<=int(addr)<=255:continue
            for t in f.findall("Target"):
                if project.casefold() not in [x.tag.casefold() for x in t.findall("Projects/*")]:continue
                groups[(group,f"{int(addr):02X}")].append({"source":Path(p).name,"file":t.get("href"),"protocol":t.findtext("Protocol")})
    seen={a["address"] for a in observed}
    return {"project":project,"sources":sources,"distinct_index_contents":len(seen_indexes),"groups":[{"group":g,"address":a,"address_observed":a in seen,
              "candidate_count":len(rs),"protocols":sorted({r["protocol"] or "unknown" for r in rs}),"candidates":rs}
              for (g,a),rs in sorted(groups.items())],
            "observed_without_index_address":sorted(seen-{a for _,a in groups}),
            "note":"Database possibilities, not installed ECUs; observed addresses do not verify variant. No vehicle requests."}
