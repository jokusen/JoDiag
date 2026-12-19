"""Offline function/address matching from explicitly selected local DDT XML entries."""
import hashlib
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

MAX_XML=8*1024*1024
def local(tag):return tag.rsplit("}",1)[-1]

def load(path,member=None):
    p=Path(path)
    if member is None:
        if p.stat().st_size>MAX_XML:raise ValueError("XML too large")
        raw=p.read_bytes()
    else:
        with zipfile.ZipFile(p) as z:
            matches=[i for i in z.infolist() if i.filename==member]
            if len(matches)!=1 or matches[0].file_size>MAX_XML:raise ValueError("Missing, ambiguous or oversized entry")
            raw=z.read(matches[0])
    if len(raw)>MAX_XML or b"\0" in raw or re.search(br"<!\s*(DOCTYPE|ENTITY)",raw,re.I):
        raise ValueError("Unsupported XML")
    root=ET.fromstring(raw)
    targets=[x for x in root.iter() if local(x.tag)=="Target"]
    if len(targets)!=1:raise ValueError("Exactly one DDT target required")
    t=targets[0]
    funcs=[x for x in t if local(x.tag)=="Function"]
    if len(funcs)!=1:raise ValueError("Exactly one DDT function required")
    f=funcs[0];addr=f.get("Address","")
    if not re.fullmatch(r"[0-9]{1,3}",addr) or not 1<=int(addr)<=254 or not f.get("Name"):
        raise ValueError("Explicit decimal physical address required")
    k=[x for x in t if local(x.tag)=="K"]
    kwp=[x for x in k[0] if local(x.tag)=="KWP"] if len(k)==1 else []
    if len(kwp)!=1:raise ValueError("Not a single KWP definition")
    init=[local(x.tag) for x in kwp[0] if local(x.tag) in ("FastInit","SlowInit")]
    if not init:raise ValueError("No explicit initialization definition")
    projects=[local(x.tag) for e in t if local(e.tag)=="Projects" for x in e]
    id_reads=[]
    for req in t.iter():
        if local(req.tag)!="Request":continue
        sent=[x for e in req if local(e.tag)=="Sent" for x in e if local(x.tag)=="SentBytes"]
        received=[x for x in req if local(x.tag)=="Received"]
        if len(sent)==1 and (sent[0].text or "").replace(" ","").upper()=="2180" and len(received)==1:
            if received[0].get("MinBytes")=="26":
                id_reads.append(req.get("Name",""))

    return {"address":f"{int(addr):02X}","function":f.get("Name"),"name":t.get("Name",""),
            "projects":projects,"initialization":init,"identity_reads":id_reads,"baud_rate":k[0].get("BaudRate"),"source":p.name,"member":member,
            "sha256":hashlib.sha256(raw).hexdigest(),"identity_verified":False}

def match(transactions,definitions,project):
    if not project:raise ValueError("Select explicit vehicle project")
    # Only valid KWP discovery source addresses, not CAN IDs or arbitrary records.
    addresses=sorted({r["ecu"] for t in transactions if t.get("protocol") in ("kwp_fast","kwp_slow") and t["command"]=="0100"
                      for r in t["records"] if r.get("status")=="ok" and re.fullmatch(r"[0-9A-F]{2}",r.get("ecu",""))})
    return {"project":project,"results":[{"address":a,"candidates":[d for d in definitions if d["address"]==a and project.lower() in [p.lower() for p in d["projects"]]],
            "identity_verified":False} for a in addresses],"note":"Address and project candidates only; not software identification or write compatibility."}
