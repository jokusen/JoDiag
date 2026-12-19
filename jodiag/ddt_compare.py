"""Offline semantic comparison of local DDT candidate definitions.
Identical files and equivalent layouts are not proof of ECU compatibility.
"""
from pathlib import Path
import hashlib
import zipfile
import json
from .database import MAX_INDEX,parse_xml,compare,FIELDS
from . import ddt_offline,ddt_address

def index_bytes(path):
    p=Path(path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            entries=[x for x in z.infolist() if x.filename.replace("\\","/").rsplit("/",1)[-1].lower()=="eculist.xml"]
            if len(entries)!=1 or entries[0].file_size>MAX_INDEX:raise ValueError("Expected one bounded index")
            return z.read(entries[0])
    if p.stat().st_size>MAX_INDEX:raise ValueError("Index too large")
    return p.read_bytes()

def indexes(paths,project,group,identifiers):
    if not 1<=len(paths)<=8:raise ValueError("Select 1–8 local sources")
    seen={};rows=[]
    for p in paths:
        raw=index_bytes(p);h=hashlib.sha256(raw).hexdigest()
        root=parse_xml(raw)
        hits=compare(root,group,identifiers,project)
        exact=sorted({x["file"] for x in hits if x["exact"] and x["project_match"] and x["file"]})
        rows.append({"source":Path(p).name,"index_sha256":h,"duplicate_of":seen.get(h),
                     "exact_files":exact,"matches":hits[:30]})
        seen.setdefault(h,Path(p).name)
    return {"project":project,"group":group,"sources":rows,"distinct_index_contents":len(seen),
            "exact_match_found":any(r["exact_files"] for r in rows),"compatibility_verified":False,
            "note":"Different hashes do not establish independent provenance or compatible software."}

def signature(field):
    # All extraction and interpretation metadata, including original unit/enum text.
    return json.dumps(field,sort_keys=True,ensure_ascii=False,allow_nan=False)

def compare_definitions(first,second):
    a=ddt_offline.catalog(*first);b=ddt_offline.catalog(*second)
    da=ddt_address.load(*first);db=ddt_address.load(*second)
    aa={r["prefix"]:r for r in a["requests"]};bb={r["prefix"]:r for r in b["requests"]}
    rows=[]
    for prefix in sorted(aa.keys()|bb.keys()):
        x=aa.get(prefix);y=bb.get(prefix)
        if x is None or y is None:
            rows.append({"prefix":prefix,"status":"one_source_only","fields":[]});continue
        xf={f["name"]:f for f in x["fields"]};yf={f["name"]:f for f in y["fields"]}
        fields=[]
        for name in sorted(xf.keys()|yf.keys()):
            status="one_source_only" if name not in xf or name not in yf else "same" if signature(xf[name])==signature(yf[name]) else "different"
            fields.append({"name":name,"status":status})
        same=x["minimum_bytes"]==y["minimum_bytes"] and all(f["status"]=="same" for f in fields)
        rows.append({"prefix":prefix,"status":"supported_subset_equal" if same else "different",
                     "minimum_bytes":[x["minimum_bytes"],y["minimum_bytes"]],"fields":fields})
    return {"source_hashes":[a["sha256"],b["sha256"]],"byte_identical":a["sha256"]==b["sha256"],
            "same_address_and_function":da["address"]==db["address"] and da["function"]==db["function"],
            "requests":rows,"skipped":[a["skipped"],b["skipped"]],
            "compatibility_verified":False,"live_authorized":False,
            "note":"Comparison covers only supported subsets, not hidden fields, session behavior or ECU software."}
