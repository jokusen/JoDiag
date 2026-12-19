"""Offline decoding of explicitly selected fixed KWP DTC triplet layout.
Never assumes the first frame is the complete fault memory.
"""
import re
from .ddt_offline import read_xml,one,children,dtc_lookup,data_index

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
        expected={"NDTC":"2","FirstDTC":"3","Status DTC":"5"}
        if len(items)!=3 or {i.get("Name"):i.get("FirstByte") for i in items}!=expected:continue
        default=one(t,"Requests").get("Endian")
        if any(i.get("Endian",default)!="Big" or i.get("BitOffset","0")!="0" for i in items):continue
        matches.append(r)
    if len(matches)!=1:raise ValueError("No unique supported local DTC layout")
    d=data_index(t)
    for name,bits in (("NDTC",8),("FirstDTC",16),("Status DTC",8)):
        if int(one(d[name],"Bits").get("count","8"))!=bits:raise ValueError("Unexpected DTC field size")
    if not isinstance(payload,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){1,62}",payload):raise ValueError("Explicit response payload required")
    b=bytes.fromhex(payload)
    if b[0]!=0x57 or (len(b)-2)%3:raise ValueError("Unexpected DTC reply format")
    count=b[1];n=(len(b)-2)//3
    if n>count:raise ValueError("More records than reported")
    rows=[]
    for i in range(n):
        pos=2+i*3;code=int.from_bytes(b[pos:pos+2],"big");status=b[pos+2]
        rows.append({"code_hex":f"{code:04X}","status_hex":f"{status:02X}",
                     "definition":dtc_lookup(path,member,"FirstDTC",code),
                     "status_definition":dtc_lookup(path,member,"Status DTC",status)})
    return {**meta,"kind":kind,"reported_count":count,"decoded_count":n,"records":rows,
            "count_matches":n==count,"fault_memory_complete_verified":False,
            "note":"First response only; no pagination, no ECU revision verification and no proof of absence of faults."}
