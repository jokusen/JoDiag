"""Offline VIN-frame evidence in a user-owned Renault iCarsoft SCN log.

Narrow known-plaintext inspection, not a general binary log decoder.
Requires a separately imported history report containing the reference VIN.
Never transmits, enrolls ECUs or establishes a live vehicle identity.
"""
from pathlib import Path
import hashlib
from . import auto_vehicle, icarsoft_history, renault_vin

MAX_BYTES=2*1024*1024
WINDOW=128

def inspect(raw,reference_vin):
    if not isinstance(raw,bytes) or not 256<len(raw)<=MAX_BYTES or not raw.startswith(b"Brand:RENAULT\nFunction:SCN\n"):
        raise ValueError("Unsupported Renault SCN recording")
    if not auto_vehicle.valid_vin(reference_vin):raise ValueError("Valid reference VIN required")
    vin=reference_vin.encode("ascii")
    candidates=[];hits=0
    for key in range(256):
        pattern=bytes(x^key for x in vin)
        pos=256
        while True:
            pos=raw.find(pattern,pos)
            if pos<0:break
            hits+=1
            if hits>256:raise ValueError("Ambiguous VIN evidence")
            start=pos-5;end=pos+20;pos+=1
            if start<256 or end>len(raw):continue
            frame=bytes(x^key for x in raw[start:end])
            if frame[:2]!=b"\x95\xf1" or frame[3:5]!=b"\x61\x81":continue
            ecu=frame[2]
            if not 1<=ecu<=254 or ecu==0xf1:continue
            target=f"{ecu:02X}"
            try:decoded=renault_vin.parse(frame.hex(" ").upper(),target)
            except ValueError:continue
            if decoded.get("vin")!=reference_vin or not decoded.get("vin_crc_verified"):continue
            req=bytes((0x82,ecu,0xf1,0x21,0x81))
            req+=bytes((sum(req)&255,))
            encoded=bytes(x^key for x in req)
            lo=max(256,start-WINDOW);p=raw.find(encoded,lo,start)
            if p<0 or raw.find(encoded,p+1,start)>=0:continue
            candidates.append({"ecu":target,"request":"2181","positive_response":"6181",
                               "request_offset":p,"response_offset":start,
                               "request_checksum_valid":True,"response_checksum_valid":True,
                               "vin_crc_verified":True,"matches_reference_vin":True})
    return {"schema":"jodiag.icarsoft_vin_evidence.v1","kind":"external_recorded_evidence",
            "source_sha256":hashlib.sha256(raw).hexdigest(),
            "candidates":candidates,"candidate_count":len(candidates),
            "vehicle_identity_verified":False,"vehicle_requests_sent":0,
            "note":"Known-VIN byte pattern and nearby checksum-valid KWP frames; full record boundaries, chronology and request pairing not independently decoded. Not a live identification or authorization."}

def load(log_path,history_path):
    p=Path(log_path)
    if p.stat().st_size>MAX_BYTES:raise ValueError("SCN recording too large")
    report=icarsoft_history.load(history_path)
    r=inspect(p.read_bytes(),report["vin"])
    r["history_sha256"]=report["source_sha256"]
    return r
