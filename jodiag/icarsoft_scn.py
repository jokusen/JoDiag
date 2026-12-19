"""Experimental, offline reader for the observed Renault SCN log container.

The record framing and zero/key-preserving XOR transformation were checked
against two local tester recordings. CAN records are tester-assembled
payloads, not raw bus frames. Unknown record types remain unclassified.
No vehicle connection, replay, enrollment or writes.
"""
from collections import Counter
import hashlib
from pathlib import Path
from . import auto_vehicle, icarsoft_history, renault_vin

MAX_BYTES=2*1024*1024
HEADER_SIZE=256
KEY=0x72

def transform(data):
    # The observed encoding is self-inverse; 00 and 72 are unchanged.
    return bytes(x if x in (0,KEY) else x^KEY for x in data)

def records(raw):
    if not isinstance(raw,bytes) or not HEADER_SIZE<len(raw)<=MAX_BYTES:
        raise ValueError("Invalid SCN recording size")
    header=raw[:HEADER_SIZE].split(b"\x00",1)[0].decode("ascii")
    if not header.startswith("Brand:RENAULT\nFunction:SCN\n"):
        raise ValueError("Unsupported Renault SCN header")
    meta={}
    for line in header.splitlines():
        if ":" not in line:raise ValueError("Malformed SCN header")
        k,v=line.split(":",1)
        if k in meta:raise ValueError("Duplicate SCN header")
        meta[k]=v
    decoded=transform(raw[HEADER_SIZE:])
    pos=0;rows=[];last_tick=None
    while pos<len(decoded):
        n=int.from_bytes(decoded[pos:pos+2],"big")
        end=pos+2+n
        if n<7 or end>len(decoded) or len(rows)>=65535:
            raise ValueError("Invalid or truncated SCN record boundary")
        body=decoded[pos+2:end]
        sequence=int.from_bytes(body[:2],"big")
        tick=int.from_bytes(body[2:6],"big")
        if sequence!=len(rows)+1:raise ValueError("SCN record sequence mismatch")
        if last_tick is not None and tick<last_tick:raise ValueError("SCN timestamp order mismatch")
        rows.append((pos+HEADER_SIZE,sequence,tick,body))
        pos=end;last_tick=tick
    # Deliberately omit serial number and UID from the derived report.
    return {k:meta[k] for k in ("Brand","Function","Version(VDB)","Version(Code)","Language") if k in meta},rows

def envelope(b):
    kind=b[6]
    if kind not in (0x51,0x52) or len(b)<10 or b[7]!=(0x1d if kind==0x51 else 0x1e):
        return "unsupported",None
    if int.from_bytes(b[8:10],"big")!=len(b)-10:
        return "invalid_outer_length",None
    if kind==0x52 and b[10:]==b"\x00\x00":
        return "no_embedded_response",None
    if len(b)<15 or b[10:12]!=b"\x01\x00" or int.from_bytes(b[12:14],"little")!=len(b)-12:
        return "unsupported_envelope",None
    return "embedded",b[14:]

def kwp(data,receive):
    if len(data)<5 or data[0]&0xc0!=0x80 or data[0]&63!=len(data)-4 or sum(data[:-1])&255!=data[-1]:
        return None
    target,source=data[1:3]
    if receive:
        if target!=0xf1 or source in (0,0xf1,255):return None
        ecu=source
    else:
        if source!=0xf1 or target in (0,0xf1,255):return None
        ecu=target
    return {"address":f"{ecu:02X}","payload":data[3:-1]}

def can(data,receive):
    # Observed tester envelope: direction marker, little-endian 11-bit
    # identifier, PCI-like length and assembled payload. No claim of
    # physical ISO-TP frame completeness or bus timing.
    if len(data)<7 or data[0]!=(8 if receive else 0):return None
    ident=int.from_bytes(data[1:5],"little")
    if not 1<=ident<=0x7ff:return None
    d=data[5:];mode=d[0]>>4
    if mode==0:
        n=d[0]&15;start=1
        if len(d)!=8 or not 1<=n<=7:return None
    elif mode==1 and receive and len(d)>=2:
        n=((d[0]&15)<<8)|d[1];start=2
        if not 8<=n<=4095 or start+n>len(d):return None
    else:return None
    payload=d[start:start+n]
    tail=d[start+n:]
    return {"address":f"{ident:03X}","payload":payload,
            "payload_form":"single" if mode==0 else "tester_assembled",
            "trailing_bytes":len(tail),"nonzero_trailing_bytes":sum(x!=0 for x in tail)}

def embedded(row,receive):
    status,data=envelope(row[3])
    if data is None:return status,None,None
    k=kwp(data,receive);c=can(data,receive)
    if k and c:return "ambiguous_transport",None,None
    if k:return "embedded","kwp_short_frame",k
    if c:return "embedded","can_record_candidate",c
    return "unclassified_embedded_data",None,None

def selector(payload):
    if not payload:return None
    n={0x01:2,0x09:2,0x19:2,0x21:2,0x22:3}.get(payload[0],1)
    return payload[:n].hex().upper() if len(payload)>=n else None

def outcome(q,a):
    if not q or not a:return "unclassified_response"
    if a[0]==0x7f and len(a)==3 and a[1]==q[0]:return "negative_response"
    if q[0]>0xbf or a[0]!=q[0]+0x40:return "service_mismatch"
    # Echoed local identifier / DID provides a stronger association.
    n={0x01:2,0x09:2,0x19:2,0x21:2,0x22:3}.get(q[0],1)
    if len(q)<n or len(a)<n or a[1:n]!=q[1:n]:return "selector_mismatch"
    return "positive_response"

def inspect(raw,reference_vin=None):
    if reference_vin is not None and not auto_vehicle.valid_vin(reference_vin):
        raise ValueError("Valid reference VIN required")
    meta,rows=records(raw)
    kinds=Counter(f"{r[3][6]:02X}" for r in rows)
    transactions=[];configs=Counter();current_cfg=None
    for i,r in enumerate(rows):
        offset,seq,tick,b=r
        # The 38/0E shape contains two big-endian ID candidates.
        # It is not a verified protocol/baud-rate configuration.
        if len(b)==21 and b[6:10]==bytes.fromhex("38 0E 00 01"):
            tx=int.from_bytes(b[10:14],"big");rx=int.from_bytes(b[14:18],"big")
            if 1<=tx<=0x1fffffff and 1<=rx<=0x1fffffff:
                current_cfg=(tx,rx);configs[current_cfg]+=1
            else:current_cfg=None
        if b[6]!=0x51:continue
        qs,qt,q=embedded(r,False)
        nxt=rows[i+1] if i+1<len(rows) and rows[i+1][3][6]==0x52 else None
        astatus,at,a=embedded(nxt,True) if nxt else ("no_adjacent_response",None,None)
        item={"request_record":seq,"request_offset":offset,"request_tick_raw":tick,
              "response_record":nxt[1] if nxt else None,"response_offset":nxt[0] if nxt else None,
              "request_container_status":qs,"response_container_status":astatus,
              "transport_candidate":qt,"response_transport_candidate":at,
              "association":"adjacent_records_only"}
        if nxt:item["tick_delta_raw"]=nxt[2]-tick
        if q:
            item.update(request_address=q["address"],request_selector=selector(q["payload"]),
                        request_payload_length=len(q["payload"]))
        if a:
            item.update(response_address=a["address"],response_payload_length=len(a["payload"]),
                        response_service=f"{a['payload'][0]:02X}")
            if at=="can_record_candidate":
                item.update(response_payload_form=a["payload_form"],response_trailing_bytes=a["trailing_bytes"],
                            response_nonzero_trailing_bytes=a["nonzero_trailing_bytes"])
        if not q or not a:
            item["status"]=astatus if not a else qs
        elif qt!=at:item["status"]="transport_mismatch"
        elif qt=="kwp_short_frame" and q["address"]!=a["address"]:
            item["status"]="source_mismatch"
        else:
            qp,ap=q["payload"],a["payload"]
            item["status"]=outcome(qp,ap)
            if qt=="kwp_short_frame":item["frame_checksums_valid"]=True
            if qt=="can_record_candidate" and current_cfg:
                item["matches_previous_id_configuration"]=(int(q["address"],16),int(a["address"],16))==current_cfg
            if item["status"]=="negative_response":item["nrc"]=f"{ap[2]:02X}"
            if qp==b"\x21\x81" and item["status"]=="positive_response" and len(ap)==21:
                field=ap[2:19]
                try:vin=field.decode("ascii")
                except UnicodeDecodeError:vin=None
                valid=auto_vehicle.valid_vin(vin)
                item["vin_syntax_valid"]=valid
                item["vin_crc_verified"]=valid and renault_vin.crc(field)==ap[19:]
                if reference_vin is not None:item["vin_matches_reference"]=valid and vin==reference_vin
        transactions.append(item)
    counts=Counter(r["status"] for r in transactions)
    transports=Counter(r["transport_candidate"] or "unclassified" for r in transactions)
    address_pairs=Counter((r["transport_candidate"],r["request_address"],r["response_address"])
                          for r in transactions if r.get("request_address") and r.get("response_address")
                          and r["transport_candidate"]==r["response_transport_candidate"])
    return {"schema":"jodiag.icarsoft_scn.v1","kind":"external_recorded_container",
            "source_sha256":hashlib.sha256(raw).hexdigest(),"source_bytes":len(raw),
            "header":meta,"record_count":len(rows),"record_bytes":len(raw)-HEADER_SIZE,
            "record_sequence_complete":True,"record_boundary_complete":True,"record_type_counts":dict(sorted(kinds.items())),
            "tick_unit_verified":False,"transaction_count":len(transactions),
            "transaction_status_counts":dict(sorted(counts.items())),"request_transport_counts":dict(sorted(transports.items())),
            "address_pairs":[{"transport_candidate":t,"request":q,"response":a,"count":n} for (t,q,a),n in sorted(address_pairs.items())],
            "id_configuration_candidates":[{"request_id":f"{q:X}","response_id":f"{a:X}","count":n} for (q,a),n in sorted(configs.items())],
            "transactions":transactions,"vehicle_identity_verified":False,"full_bus_capture_verified":False,
            "vehicle_requests_sent":0,
            "note":"Observed SCN container framing; record adjacency and service echo are not an independent bus capture. CAN IDs and assembled payloads are candidates. Tick units and configuration semantics are unverified. No live authorization."}

def load(log_path,history_path=None):
    p=Path(log_path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("SCN recording too large")
    history=icarsoft_history.load(history_path) if history_path is not None else None
    if history is not None and not history["vin"]:raise ValueError("History contains no valid VIN")
    result=inspect(p.read_bytes(),history["vin"] if history else None)
    if history:result["history_sha256"]=history["source_sha256"]
    return result
