"""Experimental, bounded standard OBD vehicle identification; no writes."""
import re
from collections import defaultdict
from .elm_probe import _exchange,probe
from .live_run import open_serial
from .can_replay import reassemble,decode
from .kwp_live import parse_reply

SETUP=("ATD","ATE0","ATL0","ATS1","ATH1","ATM0","ATR1","ATCAF1","ATCFC1","ATTP0","ATSW00")
PROTOCOLS={"4":"KWP2000 5 Baud","5":"KWP2000 FastInit","6":"CAN 11 Bit 500 kbit/s","7":"CAN 29 Bit 500 kbit/s","8":"CAN 11 Bit 250 kbit/s","9":"CAN 29 Bit 250 kbit/s"}
STATUSES={"NO DATA","UNABLE TO CONNECT","STOPPED","BUS ERROR","CAN ERROR","ERROR","?","BUFFER FULL","BUS INIT: ERROR","BUS INIT: ...ERROR","BUS INIT: ... ERROR"}

def valid_vin(v):
    return isinstance(v,str) and re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}",v) is not None and len(set(v))>1

def lines(raw):
    a=raw.upper().splitlines()
    a=[x.strip() for x in a if x.strip()]
    while a and a[0] in ("SEARCHING...","BUS INIT: OK","BUS INIT: ...OK","BUS INIT: ... OK"):a.pop(0)
    if len(a)==1 and a[0] in STATUSES:return [],a[0]
    if not a or any(x in STATUSES for x in a):raise ValueError("Unvollständige oder gemischte Antwort")
    return a,None

def can_frames(raw,protocol):
    a,status=lines(raw)
    frames=[]
    for line in a:
        parts=line.split()
        if protocol in ("7","9") and len(parts)>4 and all(re.fullmatch(r"[0-9A-F]{2}",x) for x in parts[:4]):
            parts=["".join(parts[:4])]+parts[4:]
        ident=parts[0]
        if not (re.fullmatch(r"7E[89A-F]",ident) if protocol in ("6","8") else re.fullmatch(r"18DAF1[0-9A-F]{2}",ident)):
            raise ValueError("Unerwartete CAN-Quelladresse")
        frames.append({"id":ident,"data":" ".join(parts[1:])})
    return frames,status

def discover_records(raw,protocol):
    if protocol in ("4","5"):
        a,status=lines(raw)
        if status:return []
        r=parse_reply("0100","\n".join(a))["records"]
    else:
        f,status=can_frames(raw,protocol)
        if status:return []
        r=decode("0100",f)
    if len({x["ecu"] for x in r})!=len(r):raise ValueError("Duplicate discovery response")
    return [x for x in r if x["status"]=="ok"]

def discover(raw,protocol):
    return sorted(x["ecu"] for x in discover_records(raw,protocol))

def parse_vin(raw,protocol):
    if protocol not in PROTOCOLS:raise ValueError("Nicht unterstütztes Protokoll")
    a,status=lines(raw)
    if status:return {"status":"vin_unavailable","vins":[],"adapter_status":status}
    found=[]
    if protocol in ("4","5"):
        groups=defaultdict(dict);negative=set()
        for line in a:
            if not re.fullmatch(r"[0-9A-F]{2}(?: [0-9A-F]{2}){6,66}",line):raise ValueError("Ungültiger KWP-Rahmen")
            b=bytes.fromhex(line)
            if b[0]&0xC0!=0x80 or b[0]&63!=len(b)-4 or b[1]!=0xF1 or sum(b[:-1])&255!=b[-1]:
                raise ValueError("KWP-Länge, Ziel oder Prüfsumme falsch")
            ecu=f"{b[2]:02X}";p=b[3:-1]
            if len(p)==3 and p[:2]==b"\x7f\x09":
                if ecu in negative or ecu in groups:raise ValueError("Mehrdeutige KWP-Antwort")
                negative.add(ecu);continue
            if len(p)!=7 or p[:2]!=b"\x49\x02" or not 1<=p[2]<=5 or ecu in negative or p[2] in groups[ecu]:
                raise ValueError("Ungültige FIN-Teilantwort")
            groups[ecu][p[2]]=p[3:]
        for ecu,parts in groups.items():
            if set(parts)!=set(range(1,6)):raise ValueError("FIN-Teilantwort fehlt")
            payload=b"".join(parts[i] for i in range(1,6))
            if payload[:3]!=bytes(3):raise ValueError("Unbekanntes FIN-Format")
            found.append((ecu,payload[3:]))
    else:
        frames,_=can_frames(raw,protocol);seen=set()
        for ecu,p in reassemble(frames):
            if ecu in seen:raise ValueError("Mehrdeutige CAN-Antwort")
            seen.add(ecu)
            if len(p)==3 and p[:2]==b"\x7f\x09":continue
            if len(p)!=20 or p[:3]!=b"\x49\x02\x01":raise ValueError("Unbekanntes CAN-FIN-Format")
            found.append((ecu,p[3:]))
    rows=[]
    for ecu,b in found:
        v=b.decode("ascii")
        if not valid_vin(v):raise ValueError("Ungültige FIN-Zeichen oder Länge")
        rows.append({"ecu":ecu,"vin":v})
    unique={r["vin"] for r in rows}
    return {"status":"vin_read" if len(unique)==1 else "vin_conflict" if unique else "vin_unavailable",
            "vins":rows,"vin":next(iter(unique)) if len(unique)==1 else None}

def identify(port,baud,*,confirmed=False,factory=open_serial,cancelled=lambda:False,notify=lambda s:None):
    if confirmed is not True:raise ValueError("Fahrzeugstillstand und Zündung bestätigen")
    if cancelled():return {"status":"cancelled"}
    with factory(port,baud) as t:
        adapter=probe(t)
        v=adapter["voltage_v"]
        result={"adapter":adapter,"status":"voltage_unconfirmed","protocol":None,"ecus":[],"vehicle_requests_sent":0}
        if v is None or not 11.8<=v<=15.0:return result
        try:
            for c in SETUP:
                if cancelled():return {**result,"status":"cancelled"}
                if _exchange(t,c)!="OK":raise OSError("Adapter lehnt "+c+" ab")
            if cancelled():return {**result,"status":"cancelled"}
            notify("OBD-Protokoll wird automatisch gesucht …")
            result["vehicle_requests_sent"]+=1
            raw=_exchange(t,"0100",timeout=10)
            a,status=lines(raw)
            if status:return {**result,"status":"protocol_unavailable","adapter_status":status}
            p=_exchange(t,"ATDPN").upper()
            if p.startswith("A"):p=p[1:]
            if p not in PROTOCOLS:return {**result,"status":"protocol_unsupported","protocol_number":p}
            result["protocol"]=PROTOCOLS[p];result["protocol_number"]=p
            discovery=discover_records(raw,p)
            result["ecus"]=sorted(x["ecu"] for x in discovery)
            result["standard_obd_responders"]=[{"address":x["ecu"],"advertised_pids_01_20":x["supported"],"manufacturer_identity_verified":False} for x in sorted(discovery,key=lambda x:x["ecu"])]
            if not result["ecus"]:return {**result,"status":"protocol_unavailable"}
            if cancelled():return {**result,"status":"cancelled"}
            notify("Fahrgestellnummer wird gelesen …")
            result["vehicle_requests_sent"]+=1
            raw=_exchange(t,"0902",timeout=8)
            identity=parse_vin(raw,p)
            if any(row["ecu"] not in result["ecus"] for row in identity["vins"]):
                return {**result,"status":"unexpected_vin_source","vins":identity["vins"]}
            if cancelled():return {**result,"status":"cancelled"}
            return {**result,**identity}
        finally:
            if _exchange(t,"ATPC")!="OK":raise OSError("Diagnosesitzung nicht bestätigt beendet")

def match_vehicle(result,vehicles,registry=None):
    if result.get("status")!="vin_read":return {"status":"unconfirmed","vehicle":None}
    v=result.get("vin")
    if not valid_vin(v):raise ValueError("Ungültige FIN")
    ids=set((registry or {}).get(v,[]))
    matches=[r for r in vehicles if r.get("vin")==v or r["id"] in ids]
    if len(matches)==1:
        row=matches[0]
        known={key for key,linked in (registry or {}).items() if row["id"] in linked}
        if row.get("vin"):known.add(row["vin"])
        if known!={v}:return {"status":"local_registry_conflict","vehicle":None}
        return {"status":"local_match","vehicle":row}
    return {"status":"ambiguous" if matches else "unknown_vin","vehicle":None,"wmi":v[:3]}

def ports():
    from serial.tools import list_ports
    return [{"port":p.device,"description":p.description or "",
             "preferred":"vlinker" in " ".join(str(x or "") for x in (p.description,p.product,p.manufacturer)).casefold()
             or (p.vid,p.pid)==(0x0403,0x6015)} for p in sorted(list_ports.comports())]

def preferred_port(rows):
    candidates=[r["port"] for r in rows if r["preferred"]]
    return candidates[0] if len(candidates)==1 else None
