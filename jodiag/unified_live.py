"""Experimental fixed-protocol standard OBD read session, never OEM scanning.

Explicit stationary confirmation, bounded requests, voltage check and close.
No protocol fallback, arbitrary header, writes, security or actuator services.
"""
import json,time
from pathlib import Path
from . import auto_vehicle,can_replay,kwp_live,live,elm_probe
from .live_run import open_serial,BAUDS

def setup(protocol):
    if protocol not in auto_vehicle.PROTOCOLS:raise ValueError("Select explicit supported OBD protocol")
    if protocol in ("4","5"):return kwp_live.SETUP+("ATTP"+protocol,"ATSW00")
    header="7DF" if protocol in ("6","8") else "18DB33F1"
    return ("ATD","ATE0","ATL0","ATS1","ATH1","ATM0","ATR1","ATD0","ATTP"+protocol,"ATCAF1","ATCFC1","ATSH"+header,"ATSW00")

def parse(protocol,command,raw):
    if protocol not in auto_vehicle.PROTOCOLS or command not in live.ALLOWED:raise ValueError("Unsupported read")
    if protocol in ("4","5"):return kwp_live.parse_reply(command,raw)
    frames,status=auto_vehicle.can_frames(raw,protocol)
    if status:return {"status":status,"records":[]}
    records=can_replay.decode(command,frames)
    if len({r["ecu"] for r in records})!=len(records):raise ValueError("Ambiguous response")
    return {"status":"ok" if any(r["status"]=="ok" for r in records) else "negative_response","records":records}

def capture(port,baud,path,protocol,commands=(),samples=1,*,confirmed=False,read_dtc=False,cancelled=lambda:False,
            notify=lambda r:None,factory=open_serial,delay=time.sleep,kind="recorded"):
    if confirmed is not True:raise ValueError("Confirm stationary vehicle and selected protocol")
    if kind not in ("recorded","simulation") or kind=="simulation" and factory is open_serial:raise ValueError("Invalid provenance")
    init=setup(protocol)
    if type(samples) is not int or not 1<=samples<=20 or type(read_dtc) is not bool:raise ValueError("Invalid options")
    commands=tuple(commands)
    if len(commands)>8 or len(set(commands))!=len(commands) or not set(commands)<=live.READS-{"0100"}:raise ValueError("Select up to eight distinct standard PIDs")
    p=Path(path)
    if p.suffix.lower()!=".jsonl":raise ValueError("New JSONL required")
    if cancelled():return "cancelled"
    with p.open("x",encoding="utf-8") as log:
        def record(**r):
            log.write(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n");log.flush();notify(r)
        record(event="scope",schema="jodiag.unified_live.v1",kind=kind,protocol_number=protocol,commands=list(commands),samples=samples,read_dtc=read_dtc)
        if cancelled():return "cancelled"
        with factory(port,baud) as t:
            origin=time.monotonic();known={};close_ok=False
            def voltage():
                a=elm_probe.probe(t);record(event="adapter",voltage_v=a["voltage_v"])
                return a["voltage_v"] is not None and 11.8<=a["voltage_v"]<=15
            def query(cmd):
                raw=elm_probe._exchange(t,cmd,timeout=8 if cmd=="0100" else 3)
                try:
                    row=parse(protocol,cmd,raw)
                except (ValueError,OSError) as exc:
                    record(event="invalid_response",command=cmd,raw=raw,error=str(exc));raise
                if cmd!="0100":
                    if any(r.get("ecu") not in known for r in row["records"] if r.get("ecu") is not None):
                        row["status"]="unexpected_source"
                    elif cmd!="03" and any(r["status"]=="ok" and cmd not in known[r["ecu"]] for r in row["records"]):
                        row["status"]="unadvertised_response"
                record(event="response",command=cmd,protocol="unified_"+protocol,elapsed_s=time.monotonic()-origin,raw=raw,**row)
                return row
            status="interrupted"
            try:
                def run():
                    if not voltage():return "voltage_unconfirmed"
                    for c in init:
                        if cancelled():return "cancelled"
                        if elm_probe._exchange(t,c)!="OK":raise OSError("Adapter rejected "+c)
                    if cancelled():return "cancelled"
                    if not voltage():return "voltage_unconfirmed"
                    if cancelled():return "cancelled"
                    actual=elm_probe._exchange(t,"ATDPN").upper()
                    record(event="protocol_check",phase="before_discovery",actual=actual)
                    if actual!=protocol:return "protocol_mismatch"
                    first=query("0100")
                    if first["status"]!="ok":return first["status"]
                    actual=elm_probe._exchange(t,"ATDPN").upper()
                    record(event="protocol_check",phase="after_discovery",actual=actual)
                    if actual!=protocol:return "protocol_mismatch"
                    for r in first["records"]:
                        if r["status"]=="ok":known[r["ecu"]]={"01"+v for v in r.get("supported",[])}
                    if not known:return "no_discovery"
                    if any(not any(c in supported for supported in known.values()) for c in commands):return "unsupported_pid"
                    for cmd in (("03",) if read_dtc else ())+commands*samples:
                        if cancelled():return "cancelled"
                        delay(.5)
                        if cancelled():return "cancelled"
                        row=query(cmd)
                        if row["status"]!="ok":return row["status"]
                    return "cancelled" if cancelled() else "ok"
                status=run()
            except Exception as exc:
                record(event="error",error=str(exc));raise
            finally:
                try:close_ok=elm_probe._exchange(t,"ATPC")=="OK"
                finally:record(event="close",confirmed=close_ok,status=status if close_ok else "session_close_unconfirmed")
                if not close_ok:raise OSError("Protocol close unconfirmed")
            return status

def replay(path):
    p=Path(path)
    if p.stat().st_size>16*1024*1024:raise ValueError("Recording too large")
    rows=[json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]
    if not 1<=len(rows)<=1000 or rows[0].get("schema")!="jodiag.unified_live.v1":raise ValueError("Expected unified recording")
    head=rows[0];protocol=head["protocol_number"];setup(protocol)
    if head.get("kind")!="recorded":raise ValueError("Simulation must not enter recorded-data viewer")
    if rows[-1].get("event")!="close" or rows[-1].get("confirmed") is not True or rows[-1].get("status")!="ok":raise ValueError("Only completed successful recording accepted")
    out=[];known={}
    commands=head["commands"]
    if not isinstance(commands,list) or len(commands)>8 or len(set(commands))!=len(commands) or not set(commands)<=live.READS-{"0100"} or type(head["samples"]) is not int or not 1<=head["samples"]<=20 or type(head["read_dtc"]) is not bool:raise ValueError("Invalid scope")
    expected=["0100"]+(["03"] if head["read_dtc"] else [])+commands*head["samples"]
    checks=[];voltages=[]
    for row in rows[1:-1]:
        if row.get("event")=="adapter":
            v=row.get("voltage_v")
            if type(v) not in (int,float) or not 11.8<=v<=15:raise ValueError("Voltage evidence invalid")
            voltages.append(v);continue
        if row.get("event")=="protocol_check":
            if row.get("actual")!=protocol:raise ValueError("Protocol evidence differs")
            checks.append((row.get("phase"),len(out)));continue
        if row.get("event")!="response" or row.get("protocol")!="unified_"+protocol:raise ValueError("Unexpected event")
        cmd=row["command"];parsed=parse(protocol,cmd,row["raw"])
        if parsed["status"]!="ok" or parsed["records"]!=row["records"]:raise ValueError("Response differs from recording")
        if cmd=="0100":known={r["ecu"]:{"01"+v for v in r.get("supported",[])} for r in parsed["records"] if r["status"]=="ok"}
        elif any(r.get("ecu") not in known or cmd!="03" and r["status"]=="ok" and cmd not in known[r["ecu"]] for r in parsed["records"]):raise ValueError("Unconfirmed recorded source")
        out.append({**row,**parsed})
    if len(voltages)!=2 or checks!=[("before_discovery",0),("after_discovery",1)]:raise ValueError("Missing voltage or protocol evidence")
    if [r["command"] for r in out]!=expected:raise ValueError("Recording scope differs")
    return out
