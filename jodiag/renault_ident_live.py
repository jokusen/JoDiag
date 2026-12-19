"""Experimental single Renault STD_A identification read, no write or scan.

Only a locally selected DDT definition with explicit FastInit and 2180
identification request is accepted. No extended diagnostic session, retries,
VIN request, security access, DTC clearing, actuation or arbitrary payloads.
"""
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone
from . import ddt_address,renault_kwp_id,kwp_live
from .elm_probe import _exchange
from .live_run import open_serial,BAUDS

INIT_OK={"OK","BUS INIT: OK","BUS INIT: ...OK","BUS INIT: ... OK"}

def definition(path,member,project,target):
    kwp_live.validate_target(target)
    if target is None or not isinstance(project,str) or not project.strip():
        raise ValueError("Explicit project and target required")
    d=ddt_address.load(path,member)
    if (d["address"]!=target or project.casefold() not in [p.casefold() for p in d["projects"]]
        or "FastInit" not in d["initialization"] or d["baud_rate"]!="10400"
        or not d["identity_reads"]):
        raise ValueError("Local definition does not support requested identification scope")
    return d

def capture(port,baud,output,source,member,project,target,*,confirmed=False,
            cancelled=lambda:False,factory=open_serial):
    if confirmed is not True:raise ValueError("Confirm stationary vehicle and selected ECU explicitly")
    d=definition(source,member,project,target)
    p=Path(output)
    if p.suffix.lower()!=".jsonl":raise ValueError("New JSONL evidence file required")
    if cancelled():return "cancelled"
    with p.open("x",encoding="utf-8") as log:
        def record(**row):
            log.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n");log.flush()
        record(kind="scope",project=project,target=target,definition_sha256=d["sha256"],
               definition_name=d["name"],created_utc=datetime.now(timezone.utc).isoformat())
        if cancelled():return "cancelled"
        with factory(port,baud) as t:
            try:
                for command in kwp_live.SETUP+("ATTP5","ATSW00","ATSH81"+target+"F1"):
                    if cancelled():return "cancelled"
                    if _exchange(t,command)!="OK":raise OSError("Adapter rejected "+command)
                if cancelled():return "cancelled"
                init=_exchange(t,"ATFI",timeout=8)
                record(kind="initialization",response=init)
                if init not in INIT_OK:return "init_not_confirmed"
                if cancelled():return "cancelled"
                raw=_exchange(t,"2180",timeout=3)
                record(kind="identification_raw",response=raw)
                if raw in kwp_live.STATUS:return "no_identification"
                result=renault_kwp_id.decode(raw,target)
                record(kind="identification",result=result)
                return result["status"]
            except Exception as exc:
                record(kind="error",error=str(exc));raise
            finally:
                raw=_exchange(t,"ATPC")
                record(kind="close",response=raw)
                if raw!="OK":raise OSError("KWP protocol close failed")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",required=True);p.add_argument("--baud",type=int,choices=BAUDS,default=115200)
    p.add_argument("--definition",required=True,type=Path);p.add_argument("--member")
    p.add_argument("--project",required=True);p.add_argument("--target",required=True)
    p.add_argument("--log",required=True,type=Path)
    p.add_argument("--confirm-stationary-read",action="store_true")
    a=p.parse_args()
    if not a.confirm_stationary_read:p.error("Confirm stationary vehicle explicitly")
    result=capture(a.port,a.baud,a.log,a.definition,a.member,a.project,a.target,confirmed=True)
    print(result)
    return 0 if result=="candidate_identifiers" else 1
if __name__=="__main__":raise SystemExit(main())
