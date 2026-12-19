"""Experimental ISO 14230-4 generic OBD, fixed explicit protocol, no OEM services."""
import argparse
import json
import re
from pathlib import Path
import time
from .elm_probe import _exchange
from .obd_replay import decode
from .live import READS
from .live_run import open_serial, BAUDS

PROTOCOLS={"fast":"ATTP5","slow":"ATTP4"}
SETUP=("ATD","ATE0","ATL0","ATS1","ATH1","ATM0","ATR1")
STATUS={"NO DATA","UNABLE TO CONNECT","STOPPED","BUS ERROR","ERROR","?","BUS INIT: ERROR","BUS INIT: ...ERROR","BUS INIT: ... ERROR"}

def parse_reply(command,raw):
    if command not in READS|{"03"}:raise ValueError("Unsupported KWP read")
    lines=[x.strip().upper() for x in raw.splitlines() if x.strip()]
    if lines and lines[0].startswith("BUS INIT:"):
        line=lines[0]
        if line in ("BUS INIT: OK","BUS INIT: ...OK","BUS INIT: ... OK"):
            lines.pop(0)
        else:
            # Only known complete status messages; never discard unknown bytes.
            if line not in STATUS or len(lines)!=1:raise ValueError("Unexpected KWP init result")
    if len(lines)==1 and lines[0] in STATUS:
        return {"status":lines[0],"records":[{"status":lines[0]}]}
    if not lines or any(x in STATUS or x.startswith("BUS INIT:") for x in lines):
        raise ValueError("Empty or mixed KWP response")
    records=decode(command,"\n".join(lines))
    if any("ecu" not in r for r in records) or len({r["ecu"] for r in records})!=len(records):
        raise ValueError("Unexpected or duplicate KWP response")
    return {"status":"ok" if any(r["status"]=="ok" for r in records) else "negative_response","records":records}

def validate_target(target):
    if target is not None and (not isinstance(target,str) or not re.fullmatch(r"[0-9A-F]{2}",target) or not 1<=int(target,16)<=254 or target in ("33","F1")):
        raise ValueError("Explicit uppercase physical ECU address required")
    return target

def target_reply(command,raw,target=None):
    parsed=parse_reply(command,raw)
    if target is not None and any(r.get("ecu") not in (None,target) for r in parsed["records"]):
        raise ValueError("Unexpected physical response source")
    return parsed

def capture(port,baud,path,protocol,commands=(),samples=1,*,confirmed=False,read_dtc=False,target=None,focused=False,
            cancelled=lambda:False,notify=lambda r:None,factory=open_serial,delay=time.sleep):
    if confirmed is not True:raise ValueError("Confirm stationary vehicle explicitly")
    if protocol not in PROTOCOLS:raise ValueError("Explicit fast or slow KWP protocol required")
    if type(samples) is not int or not 1<=samples<=20 or type(read_dtc) is not bool:raise ValueError("Invalid capture options")
    validate_target(target)
    if type(focused) is not bool or (target is not None and protocol!="fast") or (focused and (target is None or read_dtc)):
        raise ValueError("Focused reads require explicit FastInit target; no DTC read")
    commands=tuple(dict.fromkeys(commands))
    if focused and not 1<=len(commands)<=2:raise ValueError("Focused capture: one or two selected PIDs")
    if not set(commands)<=READS-{"0100"}:raise ValueError("Unsupported read request")
    path=Path(path)
    if path.suffix.lower()!=".jsonl":raise ValueError("New JSONL recording required")
    if cancelled():return "cancelled"
    with path.open("x",encoding="utf-8") as log:
        def record(row):
            log.write(json.dumps(row,ensure_ascii=False)+"\n");log.flush();notify(row)
        if cancelled():return "cancelled"
        with factory(port,baud) as t:
            origin=time.monotonic()
            setup=SETUP+(PROTOCOLS[protocol],"ATSW00")
            if target is not None:setup+=("ATSH81"+target+"F1",)
            def query(command):
                row={"command":command,"protocol":"kwp_"+protocol,"time_unix_s":time.time(),"elapsed_s":time.monotonic()-origin}
                if target is not None:row["target"]=target
                row["focused"]=focused
                try:
                    row["raw"]=_exchange(t,command,timeout=8 if command=="0100" else 3)
                    row.update(target_reply(command,row["raw"],target))
                except Exception as exc:
                    row.update(status="error",error=str(exc),records=[{"status":"error"}]);record(row);raise
                record(row);return row
            # Close even if setup/read failed or user cancelled. Never retry a vehicle request.
            try:
                for command in setup:
                    if cancelled():return "cancelled"
                    if _exchange(t,command)!="OK":raise OSError("Adapter rejected "+command)
                if cancelled():return "cancelled"
                first=query("0100")
                if first["status"]!="ok":return first["status"]
                supported={"01"+p for r in first["records"] for p in r.get("supported",[])}
                if not set(commands)<=supported:return "unsupported_pid"
                requests=(("03",) if read_dtc else ())+commands*samples
                for command in requests:
                    if cancelled():return "cancelled"
                    delay(.1 if focused else .3)
                    if cancelled():return "cancelled"
                    row=query(command)
                    if row["status"]!="ok":return row["status"]
                return "cancelled" if cancelled() else "ok"
            finally:
                # ATPC closes the adapter protocol; automatic periodic wakeups were disabled.
                # Failure is surfaced, not silently reported as a successful capture.
                if _exchange(t,"ATPC")!="OK":raise OSError("KWP protocol close failed")

def replay(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Recording too large")
    result=[];protocol=None;previous_target=None
    with p.open(encoding="utf-8") as f:
        for i,line in enumerate(f):
            if i>=10000:raise ValueError("Too many transactions")
            row=json.loads(line)
            if row.get("protocol") not in ("kwp_fast","kwp_slow") or protocol is not None and protocol!=row["protocol"]:
                raise ValueError("Mixed or unknown KWP protocol")
            target=validate_target(row.get("target"))
            if (i and target!=previous_target) or (target is not None and row["protocol"]!="kwp_fast"):
                raise ValueError("Mixed or invalid physical target")
            previous_target=target
            protocol=row["protocol"];cmd=row["command"]
            if cmd not in READS|{"03"}:raise ValueError("Unsupported recorded request")
            if row["status"]=="error":
                records=[{"status":"error"}]
            else:
                parsed=target_reply(cmd,row["raw"],target)
                if row["status"]!=parsed["status"]:raise ValueError("Recorded status mismatch")
                records=parsed["records"]
            result.append({k:v for k,v in row.items() if k!="records"}|{"records":records})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",required=True);p.add_argument("--baud",type=int,choices=BAUDS,default=115200)
    p.add_argument("--protocol",required=True,choices=PROTOCOLS)
    p.add_argument("--pid",action="append",choices=sorted(READS-{"0100"}),default=[])
    p.add_argument("--target",help="Explicit physical ECU address (FastInit only)")
    p.add_argument("--focused",action="store_true",help="One or two selected PIDs, 100 ms inter-request pause")
    p.add_argument("--dtc",action="store_true");p.add_argument("--samples",type=int,choices=range(1,21),default=1)
    p.add_argument("--log",required=True,type=Path);p.add_argument("--confirm-stationary-read",action="store_true")
    a=p.parse_args()
    if not a.confirm_stationary_read:p.error("Confirm stationary vehicle explicitly")
    r=capture(a.port,a.baud,a.log,a.protocol,a.pid,a.samples,confirmed=True,read_dtc=a.dtc,target=a.target,focused=a.focused,notify=lambda row:print(json.dumps(row,ensure_ascii=False)))
    print("Capture ended: "+r);return 0 if r=="ok" else 1
if __name__=="__main__":raise SystemExit(main())
