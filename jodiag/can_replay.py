"""Offline classic CAN/ISO-TP normal addressing. No bus or adapter access."""
import json
import re
from pathlib import Path
from .obd_replay import PIDS, dtc, numeric_pid, STATE_PIDS, state_pid

def reassemble(frames,*,frame_size=8):
    """One bounded recorded transaction, response frames only; no flow-control TX."""
    if frame_size not in (7,8):raise ValueError("Unsupported frame size")
    if not isinstance(frames,list) or not 1<=len(frames)<=4096:
        raise ValueError("Invalid frame list")
    pending={}; complete=[]
    for f in frames:
        if not isinstance(f,dict) or set(f)!={"id","data"}:
            raise ValueError("Expected id and data")
        ident=f["id"]; data=f["data"]
        if not isinstance(ident,str) or not re.fullmatch(r"(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})",ident):
            raise ValueError("Explicit 11/29 bit CAN ID required")
        if int(ident,16)>(0x7ff if len(ident)==3 else 0x1fffffff):
            raise ValueError("CAN ID outside range")
        ident=ident.upper()
        if not isinstance(data,str) or not re.fullmatch(r"[0-9a-fA-F]{2}(?: [0-9a-fA-F]{2}){0,7}",data):
            raise ValueError("Classic CAN data bytes expected")
        b=bytes.fromhex(data); kind=b[0]>>4
        if len(b)>frame_size:raise ValueError("Frame exceeds selected size")
        if kind==0:
            n=b[0]&15
            if ident in pending or not 1<=n<=frame_size-1 or n>len(b)-1:
                raise ValueError("Invalid or overlapping single frame")
            complete.append((ident,b[1:n+1]))
        elif kind==1:
            if len(b)!=frame_size or ident in pending:raise ValueError("Invalid or overlapping first frame")
            n=((b[0]&15)<<8)|b[1]
            if not frame_size<=n<=4095:raise ValueError("Unsupported payload length")
            pending[ident]=(n,1,bytearray(b[2:]))
        elif kind==2:
            if ident not in pending:raise ValueError("Orphan consecutive frame")
            n,seq,payload=pending[ident]
            if b[0]&15!=seq or len(b)<2:raise ValueError("Wrong sequence")
            remaining=n-len(payload)
            if remaining>frame_size-1 and len(b)!=frame_size:raise ValueError("Short intermediate frame")
            payload.extend(b[1:1+remaining])
            if len(payload)==n:
                complete.append((ident,bytes(payload)));del pending[ident]
            else:pending[ident]=(n,(seq+1)%16,payload)
        else:
            raise ValueError("Only recorded response SF/FF/CF supported")
    if pending:raise ValueError("Incomplete ISO-TP response")
    return complete

def decode(command,frames):
    if not isinstance(command,str) or not re.fullmatch(r"(?:01[0-9A-Fa-f]{2}|03|22[0-9A-Fa-f]{4})",command):
        raise ValueError("Unsupported read request")
    c=bytes.fromhex(command)
    if c[0]==1 and c[1] not in {*PIDS,*STATE_PIDS,0,1}:raise ValueError("Unsupported PID")
    output=[]
    for ident,b in reassemble(frames):
        row={"ecu":ident,"payload":b.hex(" ").upper()}
        if len(b)==3 and b[0]==0x7f and b[1]==c[0]:
            output.append({**row,"status":"negative_response","nrc":f"{b[2]:02X}"});continue
        if b[0]!=c[0]+0x40:raise ValueError("Response service mismatch")
        if c[0]==0x22:
            if len(b)<4 or b[1:3]!=c[1:]:raise ValueError("DID mismatch or empty value")
            row.update(did=c[1:].hex().upper(),value_hex=b[3:].hex(" ").upper(),interpretation="unknown; OEM definition required")
        elif c[0]==3:
            if len(b)<2 or len(b)!=2+2*b[1]:raise ValueError("CAN DTC count mismatch")
            row.update(codes=[dtc(a,z) for a,z in zip(b[2::2],b[3::2])])
        else:
            if len(b)<2 or b[1]!=c[1]:raise ValueError("PID mismatch")
            v=b[2:];pid=c[1]
            if pid in (0,1):
                if len(v)!=4:raise ValueError("Wrong PID length")
                if pid==0:
                    mask=int.from_bytes(v,"big")
                    row.update(supported=[f"{i:02X}" for i in range(1,33) if mask&(1<<(32-i))])
                else:row.update(mil=bool(v[0]&128),dtc_count=v[0]&127)
            elif pid in STATE_PIDS:
                row.update(state_pid(pid,v))
            else:
                row.update(numeric_pid(pid,v))
        output.append({**row,"status":"ok"})
    return output

def import_log(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Log too large")
    data=json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(data,list) or not 1<=len(data)<=10000:raise ValueError("Expected bounded transaction list")
    return [{"command":r["command"],"records":decode(r["command"],r["frames"])} for r in data]
