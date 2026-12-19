"""Conservative offline DDT decoding; no transmission or executable requests.

Only fixed 21xx responses and explicitly byte-aligned scaled fields are
supported. DTC enumeration is a separate local lookup, not a fault-memory
read or automatic interpretation of an unknown ECU revision.
"""
from collections import Counter
import hashlib
import math
from pathlib import Path
import re
import zipfile
from .database import parse_xml
from .ddt_address import local, MAX_XML

def children(node,name):
    return [x for x in node if local(x.tag)==name]

def one(node,name):
    xs=children(node,name)
    if len(xs)!=1:raise ValueError("Expected one "+name)
    return xs[0]

def read_xml(path,member=None):
    p=Path(path)
    if member is None:
        if p.stat().st_size>MAX_XML:raise ValueError("Definition too large")
        raw=p.read_bytes()
    else:
        with zipfile.ZipFile(p) as z:
            xs=[i for i in z.infolist() if i.filename==member]
            if len(xs)!=1 or xs[0].file_size>MAX_XML:raise ValueError("Missing or ambiguous XML member")
            raw=z.read(xs[0])
    root=parse_xml(raw)
    targets=[x for x in root.iter() if local(x.tag)=="Target"]
    if len(targets)!=1:raise ValueError("Expected one target")
    return targets[0],{"source":p.name,"member":member,"sha256":hashlib.sha256(raw).hexdigest(),"identity_verified":False}

def data_index(target):
    result={};ambiguous=set()
    for x in children(one(target,"Datas"),"Data"):
        name=x.get("Name")
        if not name:continue
        if name in result:ambiguous.add(name)
        result[name]=x
    return {k:v for k,v in result.items() if k not in ambiguous}

def scaled_field(item,definitions,minimum,default_endian=None):
    name=item.get("Name")
    if name not in definitions:raise ValueError("missing_or_ambiguous_data")
    d=definitions[name]
    if children(d,"Bytes"):raise ValueError("unsupported_data_type")
    b=one(d,"Bits")
    sc=one(b,"Scaled")
    if len(b)!=1 or set(b.attrib)-{"count","signed"} or set(sc.attrib)-{"Unit","Step","Offset","DivideBy","Format"}:
        raise ValueError("unsupported_scaling")
    bits=int(b.get("count","8"))
    start=int(item.get("FirstByte","0"))
    if bits not in (8,16,24,32) or start<3 or int(item.get("BitOffset","0"))!=0 or start-1+bits//8>minimum:
        raise ValueError("unsupported_field_layout")
    endian=item.get("Endian",default_endian)
    if endian not in ("Big","Little"):raise ValueError("unknown_endian")
    unit=sc.get("Unit","").strip()
    if not unit:raise ValueError("unit_missing")
    step=float(sc.get("Step","1"));offset=float(sc.get("Offset") or "0");div=float(sc.get("DivideBy","1"))
    if not all(math.isfinite(x) for x in (step,offset,div)) or not div:raise ValueError("invalid_scaling")
    return {"name":name,"first_byte":start,"bytes":bits//8,"endian":endian.lower(),"signed":"signed" in b.attrib,
            "step":step,"offset":offset,"divide_by":div,"unit":unit}

def catalog(path,member=None):
    t,meta=read_xml(path,member);d=data_index(t);requests=[];skipped=Counter()
    container=one(t,"Requests");prefix_counts=Counter()
    for req in children(container,"Request"):
        try:
            sent=one(req,"Sent");received=one(req,"Received")
            cmd=(one(sent,"SentBytes").text or "").replace(" ","").upper()
            # Exclude identifiers, VIN, other services, variable outgoing
            # parameters, and repeated/shifted response records.
            if not re.fullmatch(r"21[0-9A-F]{2}",cmd) or cmd in ("2180","2181") or len(sent)!=1 or children(received,"ShiftBytesCount"):
                skipped["unsupported_request"]+=1;continue
            prefix_counts["61"+cmd[2:]]+=1
            n=int(received.get("MinBytes","0"))
            if not 3<=n<=63:raise ValueError("unsupported_response_size")
            fields=[];counts=Counter(x.get("Name") for x in children(received,"DataItem"))
            for item in children(received,"DataItem"):
                if counts[item.get("Name")]!=1:
                    skipped["duplicate_field"]+=1;continue
                try:fields.append(scaled_field(item,d,n,container.get("Endian")))
                except (ValueError,TypeError,OverflowError):skipped["unsupported_field"]+=1
            if fields:requests.append({"name":req.get("Name",""),"prefix":"61"+cmd[2:],"minimum_bytes":n,"fields":fields})
        except (ValueError,TypeError,OverflowError):skipped["unsupported_request"]+=1
    requests=[r for r in requests if prefix_counts[r["prefix"]]==1]
    return {**meta,"definition":t.get("Name",""),"requests":requests,"skipped":dict(skipped),
            "ambiguous_prefixes":sorted(k for k,n in prefix_counts.items() if n>1),
            "scope":"Offline candidate definition; no commands or compatibility claim."}

def decode(catalogue,payload,*,kind):
    if kind not in ("recorded","simulation"):raise ValueError("Explicit data provenance required")
    if not isinstance(payload,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){1,62}",payload):
        raise ValueError("Use one reassembled response payload, no headers")
    raw=bytes.fromhex(payload);prefix=raw[:2].hex().upper()
    matches=[r for r in catalogue["requests"] if r["prefix"]==prefix]
    if len(matches)!=1:raise ValueError("No unique supported response definition")
    r=matches[0]
    if len(raw)<r["minimum_bytes"]:raise ValueError("Truncated response")
    values=[]
    for f in r["fields"]:
        start=f["first_byte"]-1
        v=int.from_bytes(raw[start:start+f["bytes"]],f["endian"],signed=f["signed"])
        value=(v*f["step"]+f["offset"])/f["divide_by"]
        if not math.isfinite(value):raise ValueError("Nonfinite scaled value")
        values.append({"name":f["name"],"raw":v,"value":value,"unit":f["unit"]})
    return {"kind":kind,"definition_sha256":catalogue["sha256"],"prefix":prefix,"values":values,
            "identity_verified":False,"note":"Candidate interpretation only; confirm actual ECU revision and payload provenance."}

def dtc_lookup(path,member,field,code):
    if type(code) is not int or not 0<=code<=65535:raise ValueError("Explicit raw code integer required")
    t,meta=read_xml(path,member);d=data_index(t)
    if field not in d:raise ValueError("Unknown or ambiguous enumeration")
    b=one(d[field],"Bits");ls=one(b,"List")
    if not re.fullmatch(r"[0-9]+",b.get("count","8")) or int(b.get("count","8")) not in (8,16):
        raise ValueError("Unsupported enumeration size")
    # Require explicit DTC-related field; never interpret an arbitrary enum as a DTC.
    if not re.fullmatch(r"(?:FirstDTC|DTC_[0-9]+|Status DTC(?:_[0-9]+)?)",field,re.I):raise ValueError("Select an explicit DTC field")
    hits=[]
    for i in children(ls,"Item"):
        try:v=int(i.get("Value",""),10)
        except ValueError:continue
        if v==code:hits.append(i.get("Text",""))
    unique=set(hits)
    return {**meta,"field":field,"raw_code":code,"hex":f"{code:04X}","status":"candidate_definition" if len(unique)==1 and next(iter(unique)) else "ambiguous" if len(unique)>1 else "unknown",
            "meaning":next(iter(unique)) if len(unique)==1 else None,"note":"Local source wording; no generic DTC mapping or actual fault observation."}
