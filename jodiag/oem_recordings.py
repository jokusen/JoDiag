"""Read-only, explicitly paired manufacturer transaction replay.

No transport access, automatic addressing or executable diagnostic requests.
"""
from pathlib import Path
from collections import Counter
import hashlib,json,re
from . import can_replay,diagnostic_payload,obdb_decode,diagnostic_context

def hexbytes(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){0,4094}",value):
        raise ValueError("Explicit byte string required")
    return bytes.fromhex(value)

def response(transaction):
    transport=transaction["transport"]
    addr=transaction["response_id"]
    if transport in ("can_normal","can_extended"):
        if not isinstance(addr,str) or not re.fullmatch(r"(?:[0-9A-F]{3}|[0-9A-F]{8})",addr):raise ValueError("Explicit CAN address width required")
        frames=transaction["frames"]
        if not isinstance(frames,list) or not 1<=len(frames)<=4096:raise ValueError("Bounded frame list required")
        if any(not isinstance(f,dict) or set(f)!={"id","data"} or f["id"]!=addr for f in frames):raise ValueError("Unexpected response source")
        if transport=="can_extended":
            ext=hexbytes(transaction["address_byte"])
            if len(ext)!=1:raise ValueError("Explicit extended address byte required")
            stripped=[]
            for f in frames:
                data=hexbytes(f["data"])
                if not 2<=len(data)<=8 or data[:1]!=ext:raise ValueError("Wrong extended address")
                stripped.append({"id":addr,"data":data[1:].hex(" ").upper()})
            payloads=can_replay.reassemble(stripped,frame_size=7)
        else:payloads=can_replay.reassemble(frames)
        if len(payloads)!=1 or payloads[0][0]!=addr:raise ValueError("Expected one complete paired response")
        return payloads[0][1]
    if transport=="kwp_short":
        if not isinstance(addr,str) or not re.fullmatch(r"[0-9A-F]{2}",addr) or addr in ("00","F1","FF"):raise ValueError("Explicit KWP source required")
        b=hexbytes(transaction["frame"])
        if not 5<=len(b)<=67 or b[0]&0xC0!=0x80 or b[0]&63!=len(b)-4 or b[1]!=0xF1 or b[2]!=int(addr,16) or sum(b[:-1])&255!=b[-1]:
            raise ValueError("Invalid KWP frame, length, checksum or source")
        return b[3:-1]
    raise ValueError("Unsupported transport")

def analyze(data,profile=None):
    if not isinstance(data,dict) or data.get("schema")!="jodiag.oem_recording.v1" or data.get("kind") not in ("recorded","simulation"):
        raise ValueError("Explicit recording provenance required")
    scope=data.get("scope")
    if not isinstance(scope,str) or not scope.strip() or len(scope)>256:raise ValueError("Explicit vehicle scope required")
    tx=data.get("transactions")
    if not isinstance(tx,list) or not 1<=len(tx)<=1024:raise ValueError("Bounded transaction list required")
    if profile is not None and (profile.get("schema")!="jodiag.obdb_signals.v1" or profile["source"]["scope"]!=scope):
        raise ValueError("Reference scope differs from recording")
    rows=[]
    for i,t in enumerate(tx):
        protocol=t["protocol"]
        if protocol not in ("uds","kwp") or (t["transport"]=="kwp_short" and protocol!="kwp"):raise ValueError("Protocol/transport mismatch")
        q=hexbytes(t["request"])
        b=response(t)
        r=diagnostic_payload.decode(protocol,q.hex(" ").upper(),b.hex(" ").upper())
        row={"transaction":i,"transport":t["transport"],"response_id":t["response_id"],"decoded":r,"signals":None}
        if profile is not None and q[0] in (0x21,0x22):
            # Current OBDb implementation only qualifies ordinary 11-bit pairs.
            if t["transport"]=="can_normal" and len(t["response_id"])==3:
                selector=q.hex().upper();request_id=t.get("request_id")
                matches=[c for c in profile["commands"] if (c["request"],c["response"],c["selector"])==(request_id,t["response_id"],selector)]
                if len(matches)==1:
                    row["signals"]=obdb_decode.decode(profile,request_id,t["response_id"],selector,b.hex(" ").upper(),scope_confirmed=True,kind="simulation" if data["kind"]=="simulation" else "recorded_payload")
                    row["definition_status"]="candidate_source_filters_not_verified" if matches[0]["source_filter_metadata"] else "candidate_exact_pair"
                else:row["definition_status"]="ambiguous" if matches else "missing"
            else:row["definition_status"]="transport_not_qualified"
        rows.append(row)
    return {"schema":"jodiag.oem_replay.v1","kind":data["kind"],"scope":scope,"transactions":rows,"status_counts":dict(Counter(r["decoded"]["status"] for r in rows)),"signals_decoded":sum(len(r["signals"]["values"]) for r in rows if r["signals"] is not None),"vehicle_requests_sent":0,"identity_verified":False,"note":"Explicitly associated response frames only; no automatic ECU compatibility or hardware qualification."}

def load(path,profile=None):
    p=Path(path)
    if p.stat().st_size>8*1024*1024:raise ValueError("Recording too large")
    raw=p.read_bytes()
    if len(raw)>8*1024*1024:raise ValueError("Recording too large")
    return {**analyze(json.loads(raw),profile),"source_sha256":hashlib.sha256(raw).hexdigest()}

def reference_readiness(folder):
    """Count locally normalizable fields, ambiguous selectors and unsupported metadata."""
    from collections import Counter
    root=Path(folder);rows=[]
    for ref in diagnostic_context.reference_overview(root):
        if ref["kind"]!="obdb_signalset_v3":continue
        row={"id":ref["id"],"scope":ref["scope"],"status":ref["status"],"commands":0,"fields":0}
        if ref.get("source_files"):
            try:
                profile=obdb_decode.load(root/ref["source_files"][0],ref["id"])
                commands=profile["commands"]
                pairs=Counter((c["request"],c["response"],c["selector"]) for c in commands)
                eligible=[c for c in commands if pairs[(c["request"],c["response"],c["selector"])]==1]
                row.update(status="normalized" if commands else "no_supported_pairs",commands=len(commands),fields=sum(len(c["fields"]) for c in commands),
                           unique_pair_commands=len(eligible),unique_pair_fields=sum(len(c["fields"]) for c in eligible),
                           ambiguous_pair_groups=sum(n>1 for n in pairs.values()),skipped=profile["skipped"],
                           unresolved_address_metadata=len(profile["unresolved_address_metadata"]))
            except (ValueError,OSError) as exc:row.update(status="review_required",error=str(exc))
        rows.append(row)
    return {"schema":"jodiag.oem_reference_readiness.v1","sources":rows,"normalized_fields":sum(r["fields"] for r in rows),
            "normalized_commands":sum(r["commands"] for r in rows),"unique_pair_fields":sum(r.get("unique_pair_fields",0) for r in rows),
            "vehicle_requests_sent":0,"compatibility_verified":False}
