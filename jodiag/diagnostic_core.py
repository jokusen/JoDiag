"""Shared offline response validation for physical KWP and classic ISO-TP.

No adapter, bus or transmission implementation. Transport and protocol are
explicit; a structurally valid reply is not a verified ECU definition.
"""
import re
from . import can_replay

class ResponseError(ValueError):
    def __init__(self,status):
        super().__init__(status);self.status=status

def selector(request):
    if not isinstance(request,bytes):raise ValueError("Explicit read payload required")
    if len(request)==2 and request[0] in (1,9,0x21):
        return bytes([request[0]+0x40])+request[1:]
    if len(request)==3 and request[0]==0x22:return b"\x62"+request[1:]
    if request==b"\x17\xff\x00":return b"\x57"
    if len(request)==3 and request[:2]==b"\x19\x02":return b"\x59\x02"
    if request==b"\x03":return b"\x43"
    raise ValueError("Unsupported read selector; no write or session services")

def check_payload(request,payload):
    prefix=selector(request)
    if not isinstance(payload,bytes) or not 1<=len(payload)<=4095:raise ResponseError("invalid_payload")
    if len(payload)==3 and payload[:2]==bytes((0x7f,request[0])):
        return {"status":"response_pending" if payload[2]==0x78 else "negative_response",
                "nrc":f"{payload[2]:02X}","payload":None}
    if not payload.startswith(prefix):raise ResponseError("response_mismatch")
    if len(payload)<=len(prefix):raise ResponseError("truncated_payload")
    return {"status":"positive_response","payload":payload,"nrc":None}

def _can_id(value):
    if not isinstance(value,str) or not re.fullmatch(r"(?:[0-9A-F]{3}|[0-9A-F]{8})",value) or not 0<int(value,16)<=(0x7ff if len(value)==3 else 0x1fffffff):
        raise ValueError("Explicit CAN address width required")
    return value

def review(transport,request_id,response_id,request,wire):
    selector(request)
    if transport=="kwp":
        if not isinstance(request_id,str) or not re.fullmatch(r"[0-9A-F]{2}",request_id) or request_id!=response_id or int(request_id,16) in (0,0xf1,255):
            raise ValueError("Physical KWP pair required")
        if not isinstance(wire,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){4,66}",wire):
            raise ResponseError("invalid_frame")
        b=bytes.fromhex(wire)
        if b[0]&0xc0!=0x80 or b[0]&63!=len(b)-4 or sum(b[:-1])&255!=b[-1]:
            raise ResponseError("invalid_frame")
        if b[1]!=0xf1 or b[2]!=int(response_id,16):raise ResponseError("source_mismatch")
        payload=b[3:-1]
    elif transport=="can":
        _can_id(request_id);_can_id(response_id)
        if request_id==response_id:raise ValueError("Distinct CAN pair required")
        if isinstance(wire,list) and any(isinstance(f,dict) and isinstance(f.get("id"),str) and f["id"].upper()!=response_id for f in wire):
            raise ResponseError("source_mismatch")
        try:rows=can_replay.reassemble(wire)
        except ValueError as exc:raise ResponseError("invalid_frame") from exc
        if len(rows)!=1:raise ResponseError("ambiguous_response")
        if rows[0][0]!=response_id:raise ResponseError("source_mismatch")
        payload=rows[0][1]
    else:raise ValueError("Unsupported transport")
    return {**check_payload(request,payload),"transport":transport,
            "request_id":request_id,"response_id":response_id,"ecu_revision_verified":False,
            "vehicle_requests_sent":0,"live_scan_authorized":False}

def tester_payload(request_id,response_id,request,payload,*,configured_pair_matches):
    """Tester-assembled payload; never pretend these were raw ISO-TP frames."""
    _can_id(request_id);_can_id(response_id)
    if request_id==response_id or configured_pair_matches is not True:
        raise ResponseError("source_unconfirmed")
    return {**check_payload(request,payload),"transport":"can_tester_assembled",
            "request_id":request_id,"response_id":response_id,
            "raw_bus_frames_verified":False,"ecu_revision_verified":False,
            "vehicle_requests_sent":0,"live_scan_authorized":False}

def review_extended(request_id,response_id,request,wire,*,response_address_byte):
    """Classical CAN extended addressing; caller must explicitly supply EA.
    Remove the address byte and reassemble with six-byte CF capacity.
    """
    selector(request);_can_id(request_id);_can_id(response_id)
    if request_id==response_id or not isinstance(response_address_byte,str) or not re.fullmatch(r"[0-9A-F]{2}",response_address_byte):
        raise ValueError("Explicit distinct pair and response EA required")
    if not isinstance(wire,list) or not 1<=len(wire)<=4096:raise ResponseError("invalid_frame")
    complete=[];pending=None
    for f in wire:
        if not isinstance(f,dict) or set(f)!={"id","data"}:raise ResponseError("invalid_frame")
        if f["id"]!=response_id:raise ResponseError("source_mismatch")
        data=f["data"]
        if not isinstance(data,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){2,7}",data):raise ResponseError("invalid_frame")
        b=bytes.fromhex(data)
        if b[0]!=int(response_address_byte,16):raise ResponseError("source_mismatch")
        d=b[1:];kind=d[0]>>4
        if kind==0:
            n=d[0]&15
            if pending is not None or not 1<=n<=6 or n>len(d)-1:raise ResponseError("invalid_frame")
            complete.append(d[1:n+1])
        elif kind==1:
            if len(d)!=7 or pending is not None:raise ResponseError("invalid_frame")
            n=((d[0]&15)<<8)|d[1]
            if not 7<=n<=4095:raise ResponseError("invalid_frame")
            pending=(n,1,bytearray(d[2:]))
        elif kind==2:
            if pending is None:raise ResponseError("invalid_frame")
            n,seq,payload=pending
            if d[0]&15!=seq or len(d)<2:raise ResponseError("invalid_frame")
            remaining=n-len(payload)
            if remaining>6 and len(d)!=7:raise ResponseError("invalid_frame")
            payload.extend(d[1:1+remaining])
            if len(payload)==n:
                complete.append(bytes(payload));pending=None
            else:pending=(n,(seq+1)%16,payload)
        else:raise ResponseError("invalid_frame")
    if pending is not None:raise ResponseError("invalid_frame")
    if len(complete)!=1:raise ResponseError("ambiguous_response")
    return {**check_payload(request,complete[0]),"transport":"can_extended",
            "request_id":request_id,"response_id":response_id,"response_address_byte":response_address_byte,
            "ecu_revision_verified":False,"vehicle_requests_sent":0,"live_scan_authorized":False}
