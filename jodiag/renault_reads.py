"""Experimental, identity-gated KWP reads. No write services or automatic scan."""
import argparse
import json
from pathlib import Path
import re
import time
from . import ddt_offline,ddt_fault_response,ddt_terms,renault_ident_live,renault_kwp_id,kwp_live
from .database import FIELDS
from .elm_probe import _exchange,probe
from .live_run import open_serial,BAUDS

def identifiers(raw,target):
    r=renault_kwp_id.decode(raw,target)
    if r["status"]!="candidate_identifiers":raise ValueError("Positive identification required")
    supplier=bytes.fromhex(r["supplier_hex"])
    if any(not 32<=v<=126 for v in supplier) or not supplier.strip():
        raise ValueError("Unconfirmed supplier encoding")
    return (r["diagnostic_version"],supplier.decode("ascii").strip().upper(),r["software"],r["version"])

def identity_frame(path):
    p=Path(path)
    if p.stat().st_size>1024*1024:raise ValueError("Identity recording too large")
    rows=[json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
    frames=[r["response"] for r in rows if r.get("kind")=="identification_raw"]
    if len(frames)!=1 or not rows or rows[-1].get("kind")!="close" or rows[-1].get("response")!="OK" or any(r.get("kind")=="error" for r in rows):
        raise ValueError("Completed identification recording required")
    return frames[0]

def prepare(source,member,project,target,identity_raw,prefixes=(),*,read_dtc=False):
    if type(read_dtc) is not bool:raise ValueError("Explicit DTC option required")
    if not isinstance(prefixes,(list,tuple)) or len(prefixes)>3 or any(not isinstance(p,str) or not re.fullmatch(r"61[0-9A-F]{2}",p) for p in prefixes):
        raise ValueError("Select up to three explicit response definitions")
    if len(set(prefixes))!=len(prefixes) or not (prefixes or read_dtc):raise ValueError("Select distinct reads")
    d=renault_ident_live.definition(source,member,project,target)
    t,meta=ddt_offline.read_xml(source,member)
    if meta["sha256"]!=d["sha256"]:raise ValueError("Definition changed")
    ids=identifiers(identity_raw,target)
    entries=ddt_offline.children(ddt_offline.one(t,"AutoIdents"),"AutoIdent")
    exact=[a for a in entries if tuple(a.get(k,"").strip().upper() for k in FIELDS)==ids]
    if not exact:
        return {"status":"identity_mismatch","identifiers":list(ids),"definition_sha256":meta["sha256"],"vehicle_requests_sent":0}
    c=ddt_offline.catalog(source,member)
    if c["sha256"]!=meta["sha256"]:raise ValueError("Definition changed")
    for p in prefixes:
        if sum(r["prefix"]==p for r in c["requests"])!=1:raise ValueError("Unsupported or ambiguous response definition")
    if read_dtc:
        # Validate layout before connecting; zero-count synthetic payload is not an observation.
        x=ddt_fault_response.decode(source,member,"57 00",kind="simulation")
        if x["sha256"]!=meta["sha256"]:raise ValueError("Definition changed")
    return {"status":"ready_for_explicit_test","identifiers":list(ids),"definition_sha256":meta["sha256"],
            "catalogue":c,"prefixes":list(prefixes),"read_dtc":read_dtc,"vehicle_requests_sent":0,
            "note":"Exact local identifier match is necessary, not a hardware qualification."}

def unwrap(raw,target,service,prefix):
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){4,66}",raw):
        raise ValueError("Expected single short KWP frame")
    b=bytes.fromhex(raw)
    if b[0]&0xC0!=0x80 or b[0]&63!=len(b)-4 or b[1]!=0xF1 or b[2]!=int(target,16) or sum(b[:-1])&255!=b[-1]:
        raise ValueError("Invalid KWP frame, checksum or source")
    payload=b[3:-1]
    if len(payload)==3 and payload[:2]==bytes((0x7f,service)):
        return None,f"{payload[2]:02X}"
    if not payload.startswith(prefix):raise ValueError("Unexpected response prefix")
    return payload.hex(" ").upper(),None

def capture(port,baud,output,source,member,project,target,identity_raw,prefixes=(),*,read_dtc=False,confirmed=False,
            cancelled=lambda:False,factory=open_serial,delay=time.sleep,kind="recorded"):
    if confirmed is not True:raise ValueError("Confirm stationary vehicle and selected reads")
    if kind not in ("recorded","simulation") or (kind=="simulation" and factory is open_serial):
        raise ValueError("Simulation requires injected transport")
    plan=prepare(source,member,project,target,identity_raw,prefixes,read_dtc=read_dtc)
    if plan["status"]!="ready_for_explicit_test":return plan["status"]
    p=Path(output)
    if p.suffix.lower()!=".jsonl":raise ValueError("New JSONL recording required")
    if cancelled():return "cancelled"
    with p.open("x",encoding="utf-8") as log:
        def record(**r):
            log.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n");log.flush()
        record(event="scope",kind=kind,project=project,target=target,definition_sha256=plan["definition_sha256"],prefixes=list(prefixes),read_dtc=read_dtc)
        if cancelled():return "cancelled"
        with factory(port,baud) as t:
            try:
                v=probe(t)["voltage_v"];record(event="voltage",voltage_v=v)
                if v is None or not 11.8<=v<=15:return "voltage_unconfirmed"
                for command in ("ATPC",)+kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                    if cancelled():return "cancelled"
                    if _exchange(t,command)!="OK":raise OSError("Adapter rejected "+command)
                if cancelled():return "cancelled"
                if _exchange(t,"ATDPN")!="5":return "protocol_mismatch"
                for _ in range(22):
                    if cancelled():return "cancelled"
                    delay(.25)
                v=probe(t)["voltage_v"];record(event="voltage_recheck",voltage_v=v)
                if v is None or not 11.8<=v<=15:return "voltage_unconfirmed"
                if cancelled():return "cancelled"
                init=_exchange(t,"ATFI",timeout=8);record(event="init",raw=init)
                if init not in renault_ident_live.INIT_OK:return "init_not_confirmed"
                if cancelled():return "cancelled"
                raw=_exchange(t,"2180",timeout=3);record(event="identity",raw=raw)
                if raw in kwp_live.STATUS:return "identity_unavailable"
                parsed=renault_kwp_id.decode(raw,target)
                if parsed["status"]!="candidate_identifiers":return "identity_unavailable"
                if list(identifiers(raw,target))!=plan["identifiers"]:return "identity_changed"
                # At most three local identifier reads plus one fixed DTC read.
                commands=[("21"+x[2:],bytes.fromhex(x)) for x in prefixes]
                if read_dtc:commands.append(("17FF00",b"\x57"))
                for cmd,prefix in commands:
                    if cancelled():return "cancelled"
                    delay(.3)
                    if cancelled():return "cancelled"
                    if ddt_offline.read_xml(source,member)[1]["sha256"]!=plan["definition_sha256"]:return "definition_changed"
                    raw=_exchange(t,cmd,timeout=3)
                    record(event="response",command=cmd,raw=raw)
                    if raw in kwp_live.STATUS:return "response_unavailable"
                    payload,nrc=unwrap(raw,target,int(cmd[:2],16),prefix)
                    if nrc is not None:
                        record(event="negative",nrc=nrc);return "negative_response"
                    if cmd=="17FF00":
                        result=ddt_fault_response.decode(source,member,payload,kind=kind)
                        if result["sha256"]!=plan["definition_sha256"]:return "definition_changed"
                    else:
                        result=ddt_terms.review(ddt_offline.decode(plan["catalogue"],payload,kind=kind))
                    record(event="decoded",result=result)
                return "ok"
            except Exception as exc:
                record(event="error",error=str(exc));raise
            finally:
                raw=_exchange(t,"ATPC");record(event="close",raw=raw)
                if raw!="OK":raise OSError("KWP protocol close failed")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--definition",required=True,type=Path);p.add_argument("--member")
    p.add_argument("--project",required=True);p.add_argument("--target",required=True)
    p.add_argument("--identity-log",required=True,type=Path)
    p.add_argument("--prefix",action="append",default=[]);p.add_argument("--dtc",action="store_true")
    p.add_argument("--port");p.add_argument("--baud",type=int,choices=BAUDS,default=115200);p.add_argument("--log",type=Path)
    p.add_argument("--confirm-stationary-read",action="store_true")
    a=p.parse_args();raw=identity_frame(a.identity_log)
    if not a.confirm_stationary_read:
        result=prepare(a.definition,a.member,a.project,a.target,raw,a.prefix,read_dtc=a.dtc)
        print(json.dumps({k:v for k,v in result.items() if k!="catalogue"},ensure_ascii=False))
        return 0 if result["status"]=="ready_for_explicit_test" else 1
    if not a.port or a.log is None:p.error("Explicit port and new recording required")
    result=capture(a.port,a.baud,a.log,a.definition,a.member,a.project,a.target,raw,a.prefix,read_dtc=a.dtc,confirmed=True)
    print(result);return 0 if result=="ok" else 1
if __name__=="__main__":raise SystemExit(main())
