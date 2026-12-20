"""Bounded standard OBD inventory, separate live and freeze-frame evidence."""
import json,re,time
from pathlib import Path
from . import auto_vehicle,can_replay,obd_replay,unified_live,elm_probe
from .live_run import open_serial
from . import obd_status,obd_more,obd_workbench

PAGES=tuple(range(0,0x100,0x20))
def u16(b):return int.from_bytes(b,"big")
EXTRA={
 0x08:("Kurzzeit-Gemischkorrektur Bank 2","%",1,lambda b:(b[0]-128)*100/128),
 0x09:("Langzeit-Gemischkorrektur Bank 2","%",1,lambda b:(b[0]-128)*100/128),
 0x0A:("Kraftstoffdruck (relativ)","kPa",1,lambda b:3*b[0]),
 0x10:("Luftmassenstrom","g/s",2,lambda b:u16(b)/100),
 0x1F:("Motorlaufzeit","s",2,u16),
 0x21:("Strecke mit aktiver MIL","km",2,u16),
 0x2F:("Tankfüllstand","%",1,lambda b:b[0]*100/255),
 0x31:("Strecke seit Fehlerlöschung","km",2,u16),
 0x33:("Atmosphärendruck absolut","kPa",1,lambda b:b[0]),
 0x46:("Umgebungstemperatur","°C",1,lambda b:b[0]-40),
 0x5C:("Motoröltemperatur","°C",1,lambda b:b[0]-40),
 0x5E:("Motorkraftstoffrate","L/h",2,lambda b:u16(b)/20),
}
NUMERIC={**obd_replay.PIDS,**EXTRA}
def command(raw):
    if isinstance(raw,str):
        extra=obd_more.command(raw)
        if extra is not None:return extra
    if isinstance(raw,str) and raw in ("03","07","0A","0101","0141"):return bytes.fromhex(raw)
    if not isinstance(raw,str) or not re.fullmatch(r"(?:01[0-9A-F]{2}|02[0-9A-F]{2}00)",raw):raise ValueError("Only standard Mode 01 and freeze frame 00")
    b=bytes.fromhex(raw)
    if b[1] not in (*PAGES,*NUMERIC) and not (b[0]==2 and b[1]==2):raise ValueError("Unsupported PID")
    return b

def parse(protocol,cmd,raw):
    c=command(cmd)
    if protocol not in auto_vehicle.PROTOCOLS or not isinstance(raw,str) or len(raw)>4096:raise ValueError("Invalid protocol or reply")
    if c[0]==10 and protocol in ("4","5"):raise ValueError("Mode 0A requires CAN")
    if c[0]==5 and protocol not in ("4","5"):raise ValueError("Mode 05 requires legacy protocol")
    lines,status=auto_vehicle.lines(raw)
    if status:return {"status":status,"records":[]}
    if protocol in ("4","5"):
        payloads=[]
        for line in lines:
            if not re.fullmatch(r"[0-9A-F]{2}(?: [0-9A-F]{2}){4,66}",line):raise ValueError("Invalid KWP frame")
            b=bytes.fromhex(line)
            if b[0]&0xc0!=0x80 or b[0]&63!=len(b)-4 or b[1]!=0xf1 or b[2] in (0,0xf1,255) or sum(b[:-1])&255!=b[-1]:raise ValueError("KWP integrity or source")
            payloads.append((f"{b[2]:02X}",b[3:-1]))
    else:
        frames,_=auto_vehicle.can_frames(raw,protocol);payloads=can_replay.reassemble(frames)
    if protocol in ("4","5") and c[0]==9:payloads=obd_more.legacy_info(payloads,c)
    seen=set();rows=[]
    for ecu,b in payloads:
        if ecu in seen:raise ValueError("Duplicate response")
        seen.add(ecu)
        r={"ecu":ecu,"service":c[0],"pid":f"{c[1]:02X}" if len(c)>1 else None,"frame":0 if c[0]==2 else None,"payload_hex":b.hex().upper()}
        if len(b)==3 and b[:2]==bytes((0x7f,c[0])):
            rows.append({**r,"status":"response_pending" if b[2]==0x78 else "negative_response","nrc":f"{b[2]:02X}"});continue
        prefix=bytes([c[0]+0x40])+c[1:]
        if not b.startswith(prefix):raise ValueError("Service, PID or freeze-frame number mismatch")
        v=b[len(prefix):];pid=c[1] if len(c)>1 else None
        if c[0] in (3,7,10):
            r.update(obd_status.codes(c[0],v,can=protocol not in ("4","5")))
        elif c[0]==9:r.update(obd_more.info(pid,v,protocol not in ("4","5")))
        elif c[0]==6:r.update(obd_more.monitor(pid,v,protocol not in ("4","5")))
        elif c[0]==5:r.update(obd_more.oxygen(pid,c[2],v))
        elif cmd=="0113":r.update(obd_replay.state_pid(pid,v))
        elif cmd in ("0101","0141"):
            r.update(obd_status.monitor(pid,v))
        elif pid in PAGES:
            if len(v)!=4:raise ValueError("Invalid bitmap length")
            r["supported"]=[f"{pid+i:02X}" for i in range(1,33) if pid+i<=255 and u16(v)&(1<<(32-i))]
        elif c[0]==2 and pid==2:
            if len(v)!=2:raise ValueError("Invalid freeze DTC")
            r["freeze_dtc"]=obd_replay.dtc(*v) if any(v) else None
        elif pid in EXTRA:
            label,unit,size,fn=EXTRA[pid]
            if len(v)!=size:raise ValueError("Invalid measurement length")
            r.update(label=label,unit=unit,value=fn(v))
        else:r.update(obd_replay.numeric_pid(pid,v))
        rows.append({**r,"status":"ok"})
    return {"status":"ok" if any(r["status"]=="ok" for r in rows) else "negative_response","records":rows}

def inventory(protocol,exchange,*,freeze=False,selected=(),health=False,advanced=False,auto_select=False,cancelled=lambda:False):
    if type(freeze) is not bool or type(health) is not bool or type(advanced) is not bool or type(auto_select) is not bool or auto_select and not health:raise ValueError("Explicit freeze option")
    selected=tuple(selected)
    if auto_select and selected:raise ValueError("Automatic or manual selection, not both")
    if len(selected)>8 or len(set(selected))!=len(selected) or any(type(p) is not int or p not in NUMERIC for p in selected):raise ValueError("Select up to eight numeric PIDs")
    transactions=[];known={};freeze_known={};frozen={};coverage=[];health_rows={};advanced_rows={};automatic_plan={}
    def read(cmd):
        if cancelled():raise InterruptedError("Cancelled")
        raw=exchange(cmd);r=parse(protocol,cmd,raw)
        transactions.append({"command":cmd,"raw":raw,**r})
        if any(x["status"]=="response_pending" for x in r["records"]):raise ValueError("Pending response; no automatic retry")
        if r["status"] not in ("ok","negative_response","NO DATA"):raise ValueError("Unconfirmed communication: "+r["status"])
        return r["records"]
    def pages(service,scope,allowed=None):
        expected=None
        for pid in PAGES:
            if pid and not expected:break
            cmd=f"{service:02X}{pid:02X}"+("00" if service==2 else "")
            rows=read(cmd);ok=set()
            for r in rows:
                ecu=r["ecu"]
                if allowed is not None and ecu not in allowed:raise ValueError("Unexpected response source")
                if pid and ecu not in scope:raise ValueError("Unexpected response source")
                if r["status"]=="response_pending":raise ValueError("Pending response; no automatic retry")
                if r["status"]!="ok":continue
                if pid and ecu not in expected:raise ValueError("Unadvertised bitmap page")
                scope.setdefault(ecu,set()).update(r["supported"]);ok.add(ecu)
            if expected is not None:
                for ecu in sorted(expected-ok):coverage.append({"ecu":ecu,"service":service,"page":f"{pid:02X}","status":"missing_or_negative"})
            expected={ecu for ecu in ok if f"{pid+32:02X}" in scope[ecu]}
    def result():
        return {**({"automatic_measurement_plan":automatic_plan} if auto_select else {}),**({"advanced_status":advanced_rows} if advanced else {}),**({"emissions_status":health_rows} if health else {}),"schema":"jodiag.obd_extended.v1","protocol":protocol,
            "ecus":[{"address":e,"advertised_live_pids":sorted(v),"decodable_numeric_pids":sorted(x for x in v if int(x,16) in NUMERIC),
                "advertised_freeze_pids":sorted(freeze_known.get(e,set())),"freeze_dtc":frozen.get(e),
                "freeze_dtc_observed":e in frozen} for e,v in sorted(known.items())],
            "transactions":transactions,"coverage_warnings":coverage,"full_ecu_scan_verified":False,
            "manufacturer_ecu_identity_verified":False,"fault_memory_complete_verified":False}
    pages(1,known)
    if not known:return result()
    if health:
        health_rows.update({ecu:{} for ecu in sorted(known)})
        for cmd in ("03","07","0A","0101","0141"):
            eligible={ecu for ecu,pids in known.items() if not cmd.startswith("01") or cmd[2:] in pids}
            if cmd=="0A" and protocol in ("4","5"):
                for ecu in known:health_rows[ecu][cmd]={"status":"not_applicable_protocol"}
                continue
            for ecu in known:health_rows[ecu][cmd]={"status":"not_observed" if ecu in eligible else "not_advertised"}
            if not eligible:continue
            for r in read(cmd):
                ecu=r["ecu"]
                if ecu not in known or r["status"]=="ok" and ecu not in eligible:raise ValueError("Unexpected status response source")
                if ecu in eligible:health_rows[ecu][cmd]=r
        for ecu,items in health_rows.items():
            current=items["0141"]
            baseline=items["0101"]
            if current["status"]=="ok":
                items["0141"]=obd_status.correlate_cycle(current,baseline)
    if auto_select:
        automatic_plan.update(obd_workbench.recommendation(known,health_rows,NUMERIC))
        automatic_plan["automatic_execution"]=True
        selected=tuple(int(p,16) for p in automatic_plan["selected"])
    if advanced:advanced_rows.update(obd_more.collect(protocol,known,read,pages))
    for pid in selected:
        key=f"{pid:02X}"
        if not any(key in v for v in known.values()):continue
        for r in read("01"+key):
            if r["ecu"] not in known or r["status"]=="ok" and key not in known[r["ecu"]]:raise ValueError("Unadvertised measurement source")
    if freeze:
        pages(2,freeze_known,set(known))
        if any("02" in v for v in freeze_known.values()):
            for r in read("020200"):
                ecu=r["ecu"]
                if ecu not in freeze_known or r["status"]=="ok" and "02" not in freeze_known[ecu]:raise ValueError("Unadvertised freeze source")
                if r["status"]=="ok":frozen[ecu]=r["freeze_dtc"]
        for pid in selected:
            key=f"{pid:02X}"
            if not any(frozen.get(e) and key in v for e,v in freeze_known.items()):continue
            for r in read("02"+key+"00"):
                ecu=r["ecu"]
                if ecu not in freeze_known or r["status"]=="ok" and key not in freeze_known[ecu]:raise ValueError("Unadvertised freeze measurement")
                if r["status"]=="ok" and not frozen.get(ecu):coverage.append({"ecu":ecu,"service":2,"pid":key,"status":"freeze_dtc_unconfirmed"})
    return result()

def capture(port,baud,path,protocol,*,freeze=False,selected=(),health=False,advanced=False,auto_select=False,confirmed=False,factory=open_serial,cancelled=lambda:False,delay=time.sleep,kind="recorded"):
    if confirmed is not True:raise ValueError("Confirm stationary vehicle")
    if kind not in ("recorded","simulation") or kind=="simulation" and factory is open_serial:raise ValueError("Invalid provenance")
    setup=unified_live.setup(protocol)
    selected=tuple(selected)
    if auto_select and selected:raise ValueError("Automatic or manual selection, not both")
    if type(freeze) is not bool or type(health) is not bool or type(advanced) is not bool or type(auto_select) is not bool or auto_select and not health or len(selected)>8 or len(set(selected))!=len(selected) or any(type(p) is not int or p not in NUMERIC for p in selected):raise ValueError("Invalid selection")
    p=Path(path)
    if p.suffix.lower()!=".jsonl":raise ValueError("New JSONL required")
    with p.open("x",encoding="utf-8") as f:
        def log(**row):f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n");f.flush()
        log(event="scope",schema="jodiag.obd_extended_capture.v1",kind=kind,protocol=protocol,freeze=freeze,selected=list(selected),**({"health":True} if health else {}),**({"advanced":True} if advanced else {}),**({"auto_select":True} if auto_select else {}))
        if cancelled():return {"status":"cancelled"}
        with factory(port,baud) as t:
            status="interrupted"
            try:
                def check():
                    v=elm_probe.probe(t)["voltage_v"];log(event="voltage",value=v)
                    if v is None or not 11.8<=v<=15:raise ValueError("Voltage unconfirmed")
                check()
                for c in setup:
                    if cancelled():raise InterruptedError("Cancelled")
                    if elm_probe._exchange(t,c)!="OK":raise OSError("Setup rejected")
                check()
                actual=elm_probe._exchange(t,"ATDPN");log(event="protocol",value=actual)
                if actual!=protocol:raise ValueError("Protocol mismatch")
                def exchange(cmd):
                    command(cmd)
                    if cancelled():raise InterruptedError("Cancelled")
                    delay(.5)
                    if cancelled():raise InterruptedError("Cancelled")
                    raw=elm_probe._exchange(t,cmd,timeout=8 if cmd=="0100" else 3)
                    log(event="response",command=cmd,raw=raw)
                    if cmd=="0100":
                        actual=elm_probe._exchange(t,"ATDPN");log(event="protocol_after_discovery",value=actual)
                        if actual!=protocol:raise ValueError("Protocol changed")
                    return raw
                r=inventory(protocol,exchange,freeze=freeze,selected=selected,health=health,advanced=advanced,auto_select=auto_select,cancelled=cancelled)
                status="ok" if r["ecus"] else "no_discovery"
                return {**r,"status":status,"kind":kind}
            except InterruptedError:
                status="cancelled";return {"status":status}
            finally:
                closed=False
                try:closed=elm_probe._exchange(t,"ATPC")=="OK"
                finally:log(event="close",confirmed=closed,status=status)
                if not closed:raise OSError("Session close unconfirmed")

def replay(path):
    p=Path(path)
    if p.stat().st_size>4*1024*1024:raise ValueError("Recording too large")
    rows=[json.loads(line) for line in p.read_text(encoding="utf-8-sig").splitlines()]
    if not 5<=len(rows)<=250:raise ValueError("Invalid recording")
    h=rows[0];end=rows[-1]
    if h.get("schema")!="jodiag.obd_extended_capture.v1" or h.get("kind")!="recorded" or end!={"event":"close","confirmed":True,"status":"ok"}:raise ValueError("Completed recorded capture required")
    if [r.get("event") for r in rows[1:4]]!=["voltage","voltage","protocol"] or any(type(r.get("value")) not in (int,float) or not 11.8<=r["value"]<=15 for r in rows[1:3]) or rows[3]["value"]!=h["protocol"]:raise ValueError("Invalid setup evidence")
    rest=iter(rows[4:-1])
    def exchange(cmd):
        r=next(rest,None)
        if not r or r.get("event")!="response" or r.get("command")!=cmd:raise ValueError("Recorded sequence differs")
        if cmd=="0100":
            check=next(rest,None)
            if check!={"event":"protocol_after_discovery","value":h["protocol"]}:raise ValueError("Missing discovery protocol evidence")
        return r["raw"]
    result=inventory(h["protocol"],exchange,freeze=h["freeze"],selected=h["selected"],health=h.get("health",False),advanced=h.get("advanced",False),auto_select=h.get("auto_select",False))
    if next(rest,None) is not None:raise ValueError("Unexpected extra recording")
    return {**result,"kind":"recorded","hardware_access":False,"vehicle_requests_sent":0}
