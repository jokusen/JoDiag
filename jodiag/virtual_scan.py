"""End-to-end synthetic vehicle scan. No live adapter, sockets or hardware.

Names and address topology resemble Clio/Zoe, but identities, fault codes,
signal selectors and values below are invented fixtures, not OEM definitions.
Only the in-memory bus is permitted; never replay these commands on a car.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import (auto_vehicle,can_replay,renault_vin,renault_reads,identity_lab,
               ddt_offline,ddt_fault_response,ddt_lab,diagnostic_payload,obdb_decode)
from .kwp_lab import frame
from .simulator import SimTransport

MODELS={
    "clio_sim":("kwp",(("01","01","ABS"),("26","26","UCH"),("2C","2C","Airbag"),("6E","6E","Getriebe"),("7A","7A","Motor"))),
    "zoe_sim":("can",(("740","760","ABS"),("742","762","Servolenkung"),("743","763","Kombiinstrument"),("744","764","Klima"),
                      ("745","765","UCH"),("74D","76D","USM"),("74E","76E","Einparkhilfe"),("752","772","Airbag"),
                      ("75A","77E","Leistungselektronik"),("792","793","Ladeeinheit"),("796","7B6","LBC2"),
                      ("79B","7BB","LBC"),("79C","7BC","Bremspedal"),("7CA","7DA","Telematik"),("7E4","7EC","EVC")))
}
# Synthetic, deliberately non-manufacturer VINs.
VINS={"clio_sim":"ZZZCLABCDEF000001","zoe_sim":"ZZZEVABCDEF000002"}
SCENARIOS=("normal","missing","wrong_source","revision_mismatch","negative","truncated",
           "close_failure","cancelled","vin_conflict","low_voltage")
def frames(ident,payload):
    if len(payload)<=7:parts=[bytes([len(payload)])+payload]
    else:
        n=len(payload);parts=[bytes([0x10|(n>>8),n&255])+payload[:6]]
        parts.extend(bytes([0x20|((i+1)&15)])+payload[pos:pos+7] for i,pos in enumerate(range(6,n,7)))
    return [{"id":ident,"data":p.hex(" ").upper()} for p in parts]

def generic(model,scenario):
    protocol="5" if model=="clio_sim" else "6"
    if protocol=="5":
        discovery="\n".join(frame("41 00 08 18 00 00",ecu=x) for x in (0x6e,0x7a))
        vin="NO DATA"
    else:
        discovery="7E8 06 41 00 08 18 00 00"
        vin="\n".join(f["id"]+" "+f["data"] for f in frames("7E8",b"\x49\x02\x01"+VINS[model].encode()))
    t=SimTransport({**{c:"OK" for c in auto_vehicle.SETUP+("ATPC",)},
                    "ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"11.0V" if scenario=="low_voltage" else "12.5V",
                    "0100":discovery,"ATDPN":protocol,"0902":vin})
    r=auto_vehicle.identify("SIM",0,confirmed=True,factory=lambda *args:t)
    if not t.closed:raise AssertionError("Simulated discovery transport left open")
    return r,t.commands

class SessionFailure(Exception):pass

class Bus:
    """Exclusive in-memory ECU sessions, no injection of a real transport."""
    def __init__(self,model,scenario):
        self.model=model;self.scenario=scenario;self.transport=MODELS[model][0]
        self.active=None;self.opened=[];self.closed=[];self.trace=[];self.abort=False
        self.vin=VINS[model];self.rows=MODELS[model][1]
    def open(self,i):
        if self.abort or self.active is not None:raise AssertionError("Unsafe overlapping virtual session")
        self.active=i;self.opened.append(i)
    def close(self):
        i=self.active
        if i is None:raise AssertionError("No virtual session")
        self.active=None
        if self.scenario=="close_failure" and i==1:
            self.abort=True;raise SessionFailure("session_close_unconfirmed")
        self.closed.append(i)
    def exchange(self,operation):
        i=self.active
        if i is None or self.abort:raise AssertionError("No virtual session")
        q,a,name=self.rows[i]
        self.trace.append({"ecu":q,"operation":operation})
        if self.scenario=="missing" and i==1:raise SessionFailure("no_response")
        if self.scenario=="cancelled" and i==1 and operation=="identity":
            raise SessionFailure("cancelled")
        if self.scenario=="negative" and i==1 and operation=="faults":
            payload=b"\x7f"+(b"\x17" if self.transport=="kwp" else b"\x19")+b"\x12"
        elif operation=="identity":
            if self.transport=="kwp":
                b=bytearray.fromhex(identity_lab.payload());b[19]=i+1
                if self.scenario=="revision_mismatch" and i==1:b[19]^=0x40
                payload=bytes(b)
            else:
                payload=b"\x62\xf1\x87"+bytes([i+1+(0x40 if self.scenario=="revision_mismatch" and i==1 else 0)])
        elif operation=="vin":
            v=self.vin if not (self.scenario=="vin_conflict" and i==1) else "ZZZEVABCDEF000003"
            payload=b"\x61\x81"+v.encode()+renault_vin.crc(v.encode())
        elif operation=="faults":
            payload=(b"\x57\x01\x10\x01\x41" if i==1 else b"\x57\x00") if self.transport=="kwp" else (b"\x59\x02\xff\x12\x34\x56\x08" if i==1 else b"\x59\x02\xff")
        elif operation=="measurement":
            payload=(b"\x61\xa0\x04\x00\x08" if self.transport=="kwp" else b"\x62\x12\x34"+(800+i*10).to_bytes(2,"big"))
            if self.scenario=="truncated" and i==1:payload=payload[:-2]
        else:raise AssertionError("Unknown virtual operation")
        if self.scenario=="wrong_source" and i==1 and operation=="identity":
            a=self.rows[0][1]
        if self.transport=="kwp":return frame(payload.hex(),ecu=int(a,16))
        return frames(a,payload)

def payload(bus,raw,a,service,prefix):
    if bus.transport=="kwp":
        text,nrc=renault_reads.unwrap(raw,a,service,prefix)
        if nrc is not None:raise SessionFailure("negative_response")
        return bytes.fromhex(text)
    result=can_replay.reassemble(raw)
    if len(result)!=1 or result[0][0]!=a:raise SessionFailure("source_mismatch")
    p=result[0][1]
    if len(p)==3 and p[:2]==bytes((0x7f,service)):raise SessionFailure("negative_response")
    if not p.startswith(prefix):raise SessionFailure("response_mismatch")
    return p

def run(model,scenario="normal",*,cancelled=lambda:False):
    if model not in MODELS or scenario not in SCENARIOS:raise ValueError("Select known synthetic profile and scenario")
    bus=Bus(model,scenario)
    standard,commands=generic(model,scenario)
    identity={"standard_status":standard["status"],"status":"unconfirmed","vin":None}
    out=[];result="complete_simulation";vins=set()
    if standard.get("vin"):vins.add(standard["vin"])
    # The synthetic Clio has no generic VIN; obtain it from the virtual ABS.
    if standard["status"] not in ("vin_read","vin_unavailable"):result="discovery_blocked"
    else:
        with TemporaryDirectory() as td:
            xml=Path(td)/"synthetic.xml";xml.write_text(ddt_lab.XML,encoding="utf-8")
            ddt=ddt_offline.catalog(xml)
            for i,(q,a,name) in enumerate(bus.rows):
                if cancelled():result="cancelled";break
                row={"request":q,"response":a,"name":name,"state":"unconfirmed",
                     "identity":None,"faults":None,"measurement":None,"session_closed":False}
                bus.open(i)
                try:
                    raw=bus.exchange("identity")
                    if bus.transport=="kwp":
                        ids=list(renault_reads.identifiers(raw,a))
                        expected=["4","ABC","0025",f"73{i+1:02X}"]
                        row["identity"]=ids
                        if ids!=expected:raise SessionFailure("revision_mismatch")
                    else:
                        p=payload(bus,raw,a,0x22,b"\x62\xf1\x87")
                        row["identity"]=p[3:].hex().upper()
                        if p[3:]!=bytes([i+1]):raise SessionFailure("revision_mismatch")
                    if (bus.transport=="kwp" and i==0) or (bus.transport=="can" and i<2):
                        raw=bus.exchange("vin")
                        if bus.transport=="kwp":
                            decoded=renault_vin.parse(raw,a)
                            v=decoded.get("vin")
                            if decoded["status"]!="vin_read":raise SessionFailure("vin_unavailable")
                        else:
                            p=payload(bus,raw,a,0x21,b"\x61\x81")
                            if len(p)!=21:raise SessionFailure("invalid_vin")
                            v=p[2:19].decode("ascii")
                            if not auto_vehicle.valid_vin(v) or renault_vin.crc(p[2:19])!=p[19:]:raise SessionFailure("invalid_vin")
                        vins.add(v)
                        if len(vins)>1:raise SessionFailure("vin_conflict")
                    if not vins:raise SessionFailure("identity_unconfirmed")
                    raw=bus.exchange("faults")
                    if bus.transport=="kwp":
                        p=payload(bus,raw,a,0x17,b"\x57")
                        row["faults"]=ddt_fault_response.decode(xml,None,p.hex(" "),kind="simulation")
                        raw=bus.exchange("measurement");p=payload(bus,raw,a,0x21,b"\x61\xa0")
                        row["measurement"]=ddt_offline.decode(ddt,p.hex(" "),kind="simulation")
                    else:
                        p=payload(bus,raw,a,0x19,b"\x59\x02")
                        row["faults"]=diagnostic_payload.decode("uds","19 02 FF",p.hex(" "))
                        raw=bus.exchange("measurement");p=payload(bus,raw,a,0x22,b"\x62\x12\x34")
                        profile={"schema":"jodiag.obdb_signals.v1","source":{"scope":"synthetic"},
                                 "commands":[{"request":q,"response":a,"selector":"221234","source_filter_metadata":{},
                                              "fields":[obdb_decode.normalize({"id":"SYNTH","fmt":{"len":16,"div":10,"max":1000,"unit":"simulated"}})]}]}
                        row["measurement"]=obdb_decode.decode(profile,q,a,"221234",p.hex(" "),scope_confirmed=True)
                        if any(v["status"]!="ok" for v in row["measurement"]["values"]):raise SessionFailure("incomplete_measurement")
                    row["state"]="reviewed_simulation"
                except SessionFailure as exc:row["state"]=str(exc)
                except (ValueError,OSError) as exc:row["state"]="invalid_response"
                finally:
                    try:bus.close();row["session_closed"]=True
                    except SessionFailure:row["state"]="session_close_unconfirmed"
                out.append(row)
                if row["state"] in ("cancelled","session_close_unconfirmed","vin_conflict","identity_unconfirmed"):
                    result=row["state"];break
                if row["state"]!="reviewed_simulation":result="partial_simulation"
    if result not in ("vin_conflict","session_close_unconfirmed","cancelled","identity_unconfirmed","discovery_blocked") and len(vins)==1:
        identity.update(status="synthetic_vin_read",vin=next(iter(vins)))
    # A conflict/unsafe close/cancellation never permits association.
    return {"schema":"jodiag.virtual_scan.v1","kind":"simulation","model":model,"scenario":scenario,
            "status":result,"identity":identity,"generic_discovery":standard["ecus"],
            "expected_ecus":len(bus.rows),"reviewed_ecus":sum(r["state"]=="reviewed_simulation" for r in out),
            "ecu_results":out,"unattempted_ecus":len(bus.rows)-len(out),
            "simulated_operations":bus.trace,"simulated_adapter_commands":commands,
            "sessions_opened":bus.opened,"sessions_closed":bus.closed,
            "hardware_access":False,"vehicle_requests_sent":0,"live_scan_authorized":False,
            "note":"Synthetic identities, selectors, faults and measurements; not a Renault scan recipe or proof of hardware compatibility."}
