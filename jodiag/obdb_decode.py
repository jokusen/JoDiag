"""Offline OBDb v3 signal normalization and explicit payload decoding.

Independent implementation of documented format metadata. No bus access.
Source data remain external. Bit offsets are MSB-first in data after the
positive service/identifier echo. Missing thresholds are applied to the
scaled, unclamped value; out-of-range values are flagged, not clamped.
"""
from collections import Counter
import json
import math
import re
from . import ecu_catalog

FORMAT_REFERENCE="https://pelican.clutch.engineering/handbook/obd/extended-pids/format"
COMMAND_REFERENCE="https://pelican.clutch.engineering/handbook/obd/extended-pids/command"

def number(x):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError("Invalid numeric metadata")
    return x

def normalize(signal):
    if not isinstance(signal,dict):raise ValueError("Invalid signal")
    ident=ecu_catalog._text(signal.get("id"));name=ecu_catalog._text(signal.get("name",ident))
    f=signal.get("fmt")
    if not isinstance(f,dict) or set(f)-{"bix","len","blsb","sign","min","max","add","mul","div","unit","nullmin","nullmax","omin","omax","oval","map"}:
        raise ValueError("Unsupported format")
    bix,bits=f.get("bix",0),f.get("len")
    if type(bix) is not int or type(bits) is not int or not 1<=bits<=32 or not 0<=bix<=32760 or bix+bits>32760:
        raise ValueError("Invalid bit layout")
    signed=f.get("sign",False)
    if type(signed) is not bool or f.get("blsb",False) is not False:
        raise ValueError("Unsupported byte order or sign")
    out={"id":ident,"name":name,"start_bit":bix,"bits":bits,"signed":signed,"bit_order":"msb_first","byte_order":"big"}
    if "map" in f:
        m=f["map"]
        if not isinstance(m,dict) or not 1<=len(m)<=4096 or set(f)-{"bix","len","sign","blsb","map"}:
            raise ValueError("Unsupported enumeration")
        vals={}
        lo=-(1<<(bits-1)) if signed else 0
        hi=(1<<(bits-int(signed)))-1
        for k,v in m.items():
            if not isinstance(k,str) or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,10})",k) or not lo<=int(k)<=hi or str(int(k))!=k or not isinstance(v,dict):
                raise ValueError("Invalid enumeration key")
            vals[k]={"value":ecu_catalog._text(v.get("value")),"description":ecu_catalog._text(v.get("description",v.get("value")),2048)}
        return {**out,"kind":"enum","mapping":vals}
    unit=ecu_catalog._text(f.get("unit"));maximum=number(f.get("max"))
    minimum=number(f["min"]) if "min" in f else None
    mul,div,add=(number(f.get(k,d)) for k,d in (("mul",1),("div",1),("add",0)))
    if div==0 or (minimum is not None and minimum>maximum):raise ValueError("Invalid scale or bounds")
    nullmin=number(f["nullmin"]) if "nullmin" in f else None
    nullmax=number(f["nullmax"]) if "nullmax" in f else None
    if nullmin is not None and nullmax is not None and nullmin>=nullmax:raise ValueError("Invalid null bounds")
    return {**out,"kind":"numeric","unit":unit,"mul":mul,"div":div,"add":add,
            "min":minimum,"max":maximum,"nullmin":nullmin,"nullmax":nullmax}

def load(path,reference_id):
    catalog=ecu_catalog.load_reference(path,reference_id)
    if catalog["source"]["kind"]!="obdb_signalset_v3":raise ValueError("Select OBDb reference")
    # Read once more and verify hash before associating normalized fields.
    raw,meta=ecu_catalog.source(path,**{k:catalog["source"][k] for k in ("kind","scope","origin","revision","license_note")})
    if meta["sha256"]!=catalog["source"]["sha256"]:raise ValueError("Source changed")
    data=json.loads(raw)
    commands=[];skipped=Counter()
    for entry in catalog["entries"]:
        i=entry["source_command_index"]
        row=data["commands"][i-1]
        fields=[];seen=set()
        for signal in row["signals"]:
            try:f=normalize(signal)
            except ValueError:skipped["unsupported_signal_format"]+=1;continue
            if f["id"] in seen:raise ValueError("Duplicate signal ID within command")
            seen.add(f["id"]);fields.append(f)
        commands.append({"request":entry["request"],"response":entry["response"],
                         "selector":entry["read_selector_metadata"],"source_command_index":i,
                         "source_filter_metadata":{k:row[k] for k in ("filter","dbgfilter","din","dout","fcm1","eax","proto","baud","init","pri","tst") if k in row},
                         "fields":fields})
    return {"schema":"jodiag.obdb_signals.v1","source":catalog["source"],"commands":commands,
            "unresolved_address_metadata":catalog.get("unresolved_address_metadata",[]),
            "skipped":{**catalog["skipped"],**skipped},"vehicle_requests_sent":0,
            "format_reference":FORMAT_REFERENCE,"command_reference":COMMAND_REFERENCE,
            "scope_verified":False,"note":"Independent offline decoder; source filter metadata preserved, not interpreted as compatibility. No automatic ECU selection or command transmission."}

def decode(profile,request_id,response_id,selector,response,*,scope_confirmed=False,kind="simulation"):
    if profile.get("schema")!="jodiag.obdb_signals.v1" or scope_confirmed is not True:
        raise ValueError("Confirm selected source, scope and payload association")
    if kind not in ("simulation","recorded_payload"):raise ValueError("Explicit data provenance required")
    if not isinstance(selector,str) or not re.fullmatch(r"(?:01[0-9A-F]{2}|21[0-9A-F]{2}|22[0-9A-F]{4})",selector):raise ValueError("Unsupported selector")
    q,a=ecu_catalog.address(request_id),ecu_catalog.address(response_id)
    matches=[c for c in profile["commands"] if (c["request"],c["response"],c["selector"])==(q,a,selector)]
    if len(matches)!=1:raise ValueError("Unique exact source address/selector required")
    if not isinstance(response,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){0,4094}",response):
        raise ValueError("Explicit reassembled hexadecimal response required")
    b=bytes.fromhex(response);req=bytes.fromhex(selector)
    base={"schema":"jodiag.obdb_decoded.v1","kind":kind,"source":profile["source"],
          "request":q,"response":a,"selector":selector,"ecu_revision_verified":False,"vehicle_requests_sent":0,
          "source_filter_metadata":matches[0]["source_filter_metadata"],"request_association":"operator_asserted"}
    if len(b)==3 and b[:2]==bytes((0x7f,req[0])):return {**base,"status":"negative_response","nrc":f"{b[2]:02X}","values":[]}
    prefix=bytes((req[0]+0x40,))+req[1:]
    if not b.startswith(prefix) or len(b)<=len(prefix):raise ValueError("Wrong positive response selector")
    data=b[len(prefix):];values=[]
    for f in matches[0]["fields"]:
        start,n=f["start_bit"],f["bits"];end=start+n
        row={"id":f["id"],"name":f["name"],"value":None}
        if end>len(data)*8:row["status"]="missing_bytes"
        else:
            lo=start//8;hi=(end+7)//8
            raw=(int.from_bytes(data[lo:hi],"big")>>(hi*8-end))&((1<<n)-1)
            if f["signed"] and raw&(1<<(n-1)):raw-=1<<n
            row["raw"]=raw
            if f["kind"]=="enum":
                mapped=f["mapping"].get(str(raw));row["status"]="ok" if mapped else "unknown_enum"
                if mapped:row.update(mapped)
            else:
                value=raw*f["mul"]/f["div"]+f["add"]
                if not math.isfinite(value):raise ValueError("Nonfinite scaled value")
                row["unit"]=f["unit"]
                if (f["nullmin"] is not None and value<=f["nullmin"]) or (f["nullmax"] is not None and value>=f["nullmax"]):
                    row["status"]="source_null_threshold"
                else:
                    row["value"]=value
                    row["status"]="outside_source_range" if value>f["max"] or (f["min"] is not None and value<f["min"]) else "ok"
        values.append(row)
    return {**base,"status":"decoded","values":values,"note":"Source-defined values, no clamping; null thresholds evaluated on scaled value. Not a verified vehicle measurement or repair assessment."}
