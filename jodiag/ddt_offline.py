"""Conservative offline DDT decoding; no transmission or executable requests.

Only fixed 21xx responses and supported numeric/enum fields are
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

def field_layout(item,definitions,minimum,default_endian=None):
    name=item.get("Name")
    if name not in definitions:raise ValueError("missing_or_ambiguous_data")
    d=definitions[name]
    if children(d,"Bytes"):raise ValueError("unsupported_data_type")
    b=one(d,"Bits")
    if set(b.attrib)-{"count","signed"}:raise ValueError("unsupported_bits")
    bits=int(b.get("count","8"));start=int(item.get("FirstByte","0"))
    bit=int(item.get("BitOffset","0"));endian=item.get("Endian",default_endian)
    if endian not in ("Big","Little"):raise ValueError("unknown_endian")
    size=(bits+bit+7)//8
    if not 1<=bits<=32 or not 0<=bit<=7 or start<3 or start-1+size>minimum:
        raise ValueError("unsupported_field_layout")
    # Multi-byte little-endian packed fields are deliberately excluded:
    # upstream DDT implementations differ in extraction order.
    if endian=="Little" and size>1 and (bit or bits%8):
        raise ValueError("unsupported_little_packed")
    return b,{"name":name,"first_byte":start,"bytes":size,"bits":bits,"bit_offset":bit,
              "endian":endian.lower(),"signed":"signed" in b.attrib}

def scaled_field(item,definitions,minimum,default_endian=None):
    b,f=field_layout(item,definitions,minimum,default_endian)
    if len(b)!=1:raise ValueError("unsupported_field_type")
    if children(b,"List"):
        if f["signed"]:raise ValueError("signed_enum_unsupported")
        entries={}
        for i in children(one(b,"List"),"Item"):
            v=int(i.get("Value",""),10);label=i.get("Text","")
            if not 0<=v<2**f["bits"] or not label.strip():raise ValueError("invalid_enum")
            if str(v) in entries and entries[str(v)]!=label:raise ValueError("ambiguous_enum")
            entries[str(v)]=label
        if not entries or len(entries)>4096:raise ValueError("invalid_enum")
        return {**f,"kind":"enum","entries":entries}
    sc=one(b,"Scaled")
    if set(sc.attrib)-{"Unit","Step","Offset","DivideBy","Format"}:
        raise ValueError("unsupported_scaling")
    unit=sc.get("Unit","").strip()
    if not unit:raise ValueError("unit_missing")
    step=float(sc.get("Step","1"));offset=float(sc.get("Offset") or "0");div=float(sc.get("DivideBy","1"))
    if not all(math.isfinite(x) for x in (step,offset,div)) or not div:raise ValueError("invalid_scaling")
    return {**f,"kind":"scaled","step":step,"offset":offset,"divide_by":div,"unit":unit}

def offline_field(item,definitions,minimum,default_endian=None):
    """Additional raw representations for offline review only.
    No units, flag meanings, text encoding or signed enum meaning inferred.
    """
    try:
        return scaled_field(item,definitions,minimum,default_endian)
    except ValueError as exc:
        reason=str(exc)
        if reason=="unit_missing":
            b,f=field_layout(item,definitions,minimum,default_endian)
            sc=one(b,"Scaled")
            if set(sc.attrib)-{"Unit","Step","Offset","DivideBy","Format"}:raise
            return {**f,"kind":"raw_integer","unit":None,
                    "interpretation":"unit_unspecified_scaling_not_applied"}
        if reason=="unsupported_data_type":
            data=definitions[item.get("Name")]
            b=one(data,"Bytes")
            if children(data,"Bits") or len(b) or set(b.attrib)-{"count","ascii"}:
                raise ValueError("unsupported_byte_layout")
            count=int(b.get("count","0"))
            start=int(item.get("FirstByte","0"))
            bit=int(item.get("BitOffset","0"))
            if not 1<=count<=32 or bit!=0 or start<3 or start-1+count>minimum:
                raise ValueError("unsupported_byte_layout")
            return {"name":item.get("Name"),"first_byte":start,"bytes":count,
                    "kind":"raw_bytes","unit":None,"interpretation":"opaque_bytes_no_text_inference"}
        raise


def extract(raw,f):
    start=f["first_byte"]-1
    data=raw[start:start+f["bytes"]]
    if len(data)!=f["bytes"]:raise ValueError("Truncated field")
    bits=f["bits"];bit=f["bit_offset"]
    if f["endian"]=="big":
        shift=8*len(data)-bits-bit
        v=(int.from_bytes(data,"big")>>shift)&((1<<bits)-1)
    else:
        v=(int.from_bytes(data,"little")>>bit)&((1<<bits)-1)
    if f["signed"] and v&(1<<(bits-1)):v-=1<<bits
    return v

def catalog(path,member=None,*,include_raw=False):
    if type(include_raw) is not bool:raise ValueError("Explicit raw-field option")
    t,meta=read_xml(path,member);d=data_index(t);requests=[];skipped=Counter()
    container=one(t,"Requests");prefix_counts=Counter()
    for req in children(container,"Request"):
        try:
            sent=one(req,"Sent");received=one(req,"Received")
            cmd=(one(sent,"SentBytes").text or "").replace(" ","").upper()
            # Exclude identifiers, VIN, other services, variable outgoing
            # parameters, and repeated/shifted response records.
            if re.fullmatch(r"21[0-9A-F]{2}",cmd):prefix_counts["61"+cmd[2:]]+=1
            if not re.fullmatch(r"21[0-9A-F]{2}",cmd) or cmd in ("2180","2181") or len(sent)!=1 or children(received,"ShiftBytesCount"):
                skipped["unsupported_request"]+=1;continue
            n=int(received.get("MinBytes","0"))
            if not 3<=n<=63:raise ValueError("unsupported_response_size")
            fields=[];counts=Counter(x.get("Name") for x in children(received,"DataItem"))
            for item in children(received,"DataItem"):
                if counts[item.get("Name")]!=1:
                    skipped["duplicate_field"]+=1;continue
                try:
                    field=offline_field if include_raw else scaled_field
                    fields.append(field(item,d,n,container.get("Endian")))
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
        if f["kind"] in ("raw_integer","raw_bytes"):
            if kind!="simulation":
                raise ValueError("Extended raw fields currently require offline simulation")
            if f["kind"]=="raw_bytes":
                start=f["first_byte"]-1
                value=raw[start:start+f["bytes"]]
                if len(value)!=f["bytes"]:raise ValueError("Truncated raw field")
                value=value.hex().upper()
            else:value=extract(raw,f)
            values.append({"name":f["name"],"raw":value,"kind":f["kind"],
                           "unit":None,"interpretation":f["interpretation"]})
            continue
        v=extract(raw,f)
        if f["kind"]=="enum":
            label=f["entries"].get(str(v))
            values.append({"name":f["name"],"raw":v,"kind":"enum","meaning":label,"status":"defined" if label is not None else "unknown"})
        else:
            value=(v*f["step"]+f["offset"])/f["divide_by"]
            if not math.isfinite(value):raise ValueError("Nonfinite scaled value")
            values.append({"name":f["name"],"raw":v,"kind":"scaled","value":value,"unit":f["unit"]})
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
