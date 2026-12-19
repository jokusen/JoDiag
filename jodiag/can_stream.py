"""Offline candump classic-CAN import and selected-ID ISO-TP reconstruction.

No network, socket or adapter access. Never pairs requests to responses by
guessing CAN identifiers. Only explicitly selected response IDs are decoded.
"""
from pathlib import Path
import hashlib
import re
import math
from .can_replay import reassemble

MAX_BYTES=16*1024*1024
LINE=re.compile(r"\(([0-9]+(?:\.[0-9]+)?)\)\s+([A-Za-z0-9_.-]{1,32})\s+([0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})#([0-9A-Fa-f]{0,16})")

def valid_id(s):
    return isinstance(s,str) and re.fullmatch(r"(?:[0-9A-F]{3}|[0-9A-F]{8})",s) and int(s,16)<=(0x7ff if len(s)==3 else 0x1fffffff)

def load(path,*,kind):
    if kind not in ("recorded","simulation"):raise ValueError("Explicit provenance required")
    p=Path(path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("CAN recording too large")
    raw=p.read_bytes()
    if len(raw)>MAX_BYTES:raise ValueError("CAN recording too large")
    rows=[];prev=None;start=None
    for line in raw.decode("ascii").splitlines():
        if not line.strip():continue
        m=LINE.fullmatch(line.strip())
        if not m:raise ValueError("Unsupported candump line "+str(len(rows)+1))
        ts=float(m[1]);ident=m[3].upper();data=m[4]
        if not math.isfinite(ts) or (prev is not None and ts<prev) or not valid_id(ident) or len(data)%2:
            raise ValueError("Invalid CAN frame/time")
        if start is None:start=ts
        prev=ts
        rows.append({"time_s":ts-start,"bus":m[2],"id":ident,"data":bytes.fromhex(data).hex(" ").upper()})
        if len(rows)>100000:raise ValueError("Frame limit exceeded")
    if not rows:raise ValueError("Empty recording")
    return {"schema":"jodiag.can_stream.v1","kind":kind,"source":p.name,"sha256":hashlib.sha256(raw).hexdigest(),
            "frames":rows,"note":"Classic CAN only; relative time derived from capture timestamps."}

def inventory(stream):
    counts={}
    for f in stream["frames"]:
        k=(f["bus"],f["id"]);counts[k]=counts.get(k,0)+1
    return {"kind":stream["kind"],"sha256":stream["sha256"],"frame_count":len(stream["frames"]),
            "channels":[{"bus":b,"id":i,"frames":n} for (b,i),n in sorted(counts.items())],
            "note":"Observed CAN IDs, not identified ECUs."}

def responses(stream,bus,ids,*,max_gap_s=.5):
    if not isinstance(ids,(list,tuple)) or not 1<=len(ids)<=32 or len(set(ids))!=len(ids) or not all(valid_id(x) for x in ids):
        raise ValueError("Explicit distinct response IDs required")
    if not isinstance(bus,str) or not any(f["bus"]==bus for f in stream["frames"]):raise ValueError("Select observed bus")
    if type(max_gap_s) not in (int,float) or not math.isfinite(max_gap_s) or not 0<max_gap_s<=10:raise ValueError("Invalid frame gap")
    pending={};out=[];issues=[]
    def issue(ident,reason,t):issues.append({"id":ident,"reason":reason,"time_s":t})
    def finish(ident,frames,t):
        try:
            r=reassemble(frames)
            if len(r)!=1:raise ValueError("Expected one response")
            out.append({"id":ident,"time_s":t,"payload":r[0][1].hex(" ").upper()})
        except ValueError as exc:issue(ident,str(exc),t)
    for f in stream["frames"]:
        if f["bus"]!=bus or f["id"] not in ids:continue
        ident=f["id"];t=f["time_s"];b=bytes.fromhex(f["data"])
        if ident in pending and t-pending[ident][2]>max_gap_s:
            issue(ident,"interframe_timeout",t);del pending[ident]
        if not b:
            issue(ident,"empty_frame",t);pending.pop(ident,None);continue
        typ=b[0]>>4;frame={"id":ident,"data":f["data"]}
        if typ in (0,1) and ident in pending:
            issue(ident,"interrupted_response",t);del pending[ident]
        if typ==0:finish(ident,[frame],t)
        elif typ==1:
            if len(b)!=8 or not 8<=((b[0]&15)<<8|b[1])<=4095:issue(ident,"invalid_first_frame",t);continue
            pending[ident]=([frame],((b[0]&15)<<8)|b[1],t,6,1)
        elif typ==2:
            if ident not in pending:issue(ident,"orphan_consecutive_frame",t);continue
            frames,n,_,received,seq=pending[ident]
            if b[0]&15!=seq or len(b)<2 or (n-received>7 and len(b)!=8):
                issue(ident,"invalid_sequence_or_length",t);del pending[ident];continue
            frames.append(frame);received+=len(b)-1
            if received>=n:finish(ident,frames,t);del pending[ident]
            else:pending[ident]=(frames,n,t,received,(seq+1)%16)
        else:
            issue(ident,"not_response_data_frame",t);pending.pop(ident,None)
    for ident,(_,_,t,_,_) in pending.items():issue(ident,"incomplete_response",t)
    return {"kind":stream["kind"],"source_sha256":stream["sha256"],"bus":bus,"selected_ids":list(ids),
            "responses":out,"issues":issues,"request_association_verified":False,
            "note":"Response completion times; no inferred request pairing or missing-traffic guarantee."}
