"""Offline decoding of explicitly selected fixed KWP DTC triplet layout.
Never assumes the first frame is the complete fault memory.
"""
import re
from .ddt_offline import read_xml,one,children,dtc_lookup,data_index

# Two explicitly supported layouts; the split status layout uses the
# Big-endian bit offsets from the selected local XML, not generic OBD flags.
LAYOUTS={
    "triplet_status":{"NDTC":(2,0,8),"FirstDTC":(3,0,16),"Status DTC":(5,0,8)},
    "triplet_split_status":{"NDTC":(2,0,8),"FirstDTC":(3,0,16),
        "Type Of Fault":(5,0,1),"Historical Failure":(5,1,1),"Current Failure":(5,2,1),
        "Standard Fault":(5,3,5),"Specific Fault":(5,3,5)}
}

def _enum(d,name,value):
    bits=one(d[name],"Bits");ls=one(bits,"List")
    hits={i.get("Text","") for i in children(ls,"Item") if i.get("Value","").isdigit() and int(i.get("Value"))==value}
    return {"field":name,"raw_code":value,"meaning":next(iter(hits)) if len(hits)==1 else None,
            "status":"candidate_definition" if len(hits)==1 and next(iter(hits)) else "ambiguous" if len(hits)>1 else "unknown"}

def decode(path,member,payload,*,kind):
    if kind not in ("recorded","simulation"):raise ValueError("Explicit data provenance required")
    t,meta=read_xml(path,member)
    # Require the local definition to describe the exact first-record layout.
    matches=[]
    for r in children(one(t,"Requests"),"Request"):
        if r.get("Name")!="ReadDTC":continue
        s=one(r,"Sent");rec=one(r,"Received")
        if (one(s,"SentBytes").text or "").strip().upper()!="17FF00":continue
        if (one(rec,"ShiftBytesCount").text or "").strip()!="3" or rec.get("MinBytes")!="2":continue
        items=children(rec,"DataItem")
        default=one(t,"Requests").get("Endian")
        if any(i.get("Endian",default)!="Big" for i in items):continue
        for layout,expected in LAYOUTS.items():
            if len(items)!=len(expected):continue
            if {i.get("Name"):(i.get("FirstByte"),i.get("BitOffset","0")) for i in items}!={name:(str(pos),str(off)) for name,(pos,off,_) in expected.items()}:continue
            matches.append(layout)
    if len(matches)!=1:raise ValueError("No unique supported local DTC layout")
    layout=matches[0]
    d=data_index(t)
    for name,(_,_,bits) in LAYOUTS[layout].items():
        if name not in d:raise ValueError("Missing or ambiguous DTC field")
        b=one(d[name],"Bits")
        if int(b.get("count","8"))!=bits or "signed" in b.attrib:raise ValueError("Unexpected DTC field size")
        if name!="NDTC":one(b,"List")
    if not isinstance(payload,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){1,62}",payload):raise ValueError("Explicit response payload required")
    b=bytes.fromhex(payload)
    if b[0]!=0x57 or (len(b)-2)%3:raise ValueError("Unexpected DTC reply format")
    count=b[1];n=(len(b)-2)//3
    if n>count:raise ValueError("More records than reported")
    rows=[]
    for i in range(n):
        pos=2+i*3;code=int.from_bytes(b[pos:pos+2],"big");status=b[pos+2]
        row={"code_hex":f"{code:04X}","status_hex":f"{status:02X}",
             "definition":dtc_lookup(path,member,"FirstDTC",code)}
        if layout=="triplet_status":
            row["status_definition"]=dtc_lookup(path,member,"Status DTC",status)
        else:
            fields={name:_enum(d,name,(status>>(8-off-bits))&((1<<bits)-1))
                    for name,(_,off,bits) in LAYOUTS[layout].items() if name not in ("NDTC","FirstDTC")}
            selected="Specific Fault" if fields["Type Of Fault"]["raw_code"] else "Standard Fault"
            row["status_definition"]={"type":fields["Type Of Fault"],"historical":fields["Historical Failure"],
                    "current":fields["Current Failure"],"selected_fault":fields[selected],
                    "interpretation":"Local XML candidate; not independently verified on vehicle"}
        rows.append(row)
    return {**meta,"kind":kind,"status_layout":layout,"reported_count":count,"decoded_count":n,"records":rows,
            "count_matches":n==count,"fault_memory_complete_verified":False,
            "note":"First response only; no pagination, no ECU revision verification and no proof of absence of faults."}
