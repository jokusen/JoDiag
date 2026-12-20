"""Read-only interpretation of explicitly associated response payloads."""
import re
BITS=("test_failed","test_failed_this_cycle","pending","confirmed","test_not_completed_since_clear","failed_since_clear","test_not_completed_this_cycle","warning_requested")
def decode(protocol,request,response):
    if protocol not in ("uds","kwp"):raise ValueError("Explicit protocol required")
    for x in (request,response):
        if not isinstance(x,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){0,4094}",x):raise ValueError("Explicit hex payload required")
    q=bytes.fromhex(request);r=bytes.fromhex(response)
    if not ((protocol=="uds" and ((len(q)==3 and (q[0]==0x22 or q[:2] in (b"\x19\x01",b"\x19\x02"))) or q==b"\x19\x0a")) or (protocol=="kwp" and len(q)==2 and q[0]==0x21)):
        raise ValueError("Unsupported read request")
    base={"protocol":protocol,"request":request.upper(),"response":response.upper(),"identity_verified":False,"request_association":"operator_asserted"}
    if len(r)==3 and r[:2]==bytes((0x7f,q[0])):return {**base,"status":"negative_response","nrc":f"{r[2]:02X}"}
    if q[:2]==b"\x19\x01":
        if len(r)!=6 or r[:2]!=b"\x59\x01":raise ValueError("Unexpected UDS count response")
        return {**base,"status":"ok","availability_mask":r[2],"requested_mask":q[2],"dtc_format_raw":r[3],"dtc_count":int.from_bytes(r[4:],"big"),"fault_memory_complete_verified":False}
    if q[:2] in (b"\x19\x02",b"\x19\x0a"):
        if len(r)<3 or r[:2]!=bytes((0x59,q[1])) or (len(r)-3)%4:raise ValueError("Unexpected UDS DTC response")
        mask=r[2];records=[];seen=set()
        for i in range(3,len(r),4):
            code=r[i:i+3].hex().upper();status=r[i+3]
            if code in seen:raise ValueError("Duplicate DTC record")
            seen.add(code)
            records.append({"code_hex":code,"status_raw":status,"status_bits":{name:bool(status&(1<<bit)) if mask&(1<<bit) else None for bit,name in enumerate(BITS)},
                            "matches_requested_supported_mask":bool(status&mask&q[2]) if len(q)==3 else None})
        return {**base,"status":"ok","availability_mask":mask,"requested_mask":q[2] if len(q)==3 else None,"records":records,"fault_memory_complete_verified":False}
    expected=bytes((q[0]+0x40,))+q[1:]
    if not r.startswith(expected) or len(r)<=len(expected):raise ValueError("Unexpected response identifier")
    return {**base,"status":"ok","identifier":q[1:].hex().upper(),"value_hex":r[len(expected):].hex(" ").upper(),"meaning":"local definition required"}
