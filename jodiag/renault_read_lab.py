"""End-to-end synthetic OEM read sessions, including fail-closed paths."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from . import renault_reads as reads,ddt_lab,identity_lab,kwp_live
from .kwp_lab import frame
from .simulator import SimTransport

XML=ddt_lab.XML.replace('<Target Name="Synthetic">','<Target Name="Synthetic"><Projects><x65/></Projects><Function Name="Synthetic" Address="122"/><K BaudRate="10400"><KWP><FastInit/></KWP></K><AutoIdents><AutoIdent DiagVersion="4" Supplier="ABC" Soft="0025" Version="7308"/></AutoIdents>').replace('<Requests Endian="Big">','<Requests Endian="Big"><Request Name="Identity"><Sent><SentBytes>2180</SentBytes></Sent><Received MinBytes="26"/></Request>')

def run(name):
    old=frame(identity_lab.payload(),ecu=0x7a)
    responses={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATFI","ATPC")}
    responses.update({"ATI":"SIM","STDI":"SIM","VTVERS":"SIM","ATRV":"12.5V","ATDPN":"5","2180":old,"21A0":frame("61 A0 04 00 08",ecu=0x7a),"17FF00":frame("57 02 10 01 41",ecu=0x7a)})
    xml=XML;expected="ok";prefixes=["61A0"];dtc=True
    if name=="mismatch":xml=XML.replace('Version="7308"','Version="7309"');expected="identity_mismatch"
    elif name=="changed_identity":
        b=bytearray.fromhex(identity_lab.payload());b[19]^=1
        responses["2180"]=frame(b.hex(),ecu=0x7a);expected="identity_changed"
    elif name=="negative":responses["21A0"]=frame("7F 21 12",ecu=0x7a);expected="negative_response"
    elif name=="no_data":responses["21A0"]="NO DATA";expected="response_unavailable"
    elif name=="wrong_source":responses["21A0"]=frame("61 A0 04 00 08",ecu=0x6e);expected="ValueError"
    elif name=="bad_checksum":responses["21A0"]=responses["21A0"][:-2]+f"{int(responses['21A0'][-2:],16)^1:02X}";expected="ValueError"
    elif name=="truncated":responses["21A0"]=frame("61 A0 04",ecu=0x7a);expected="ValueError"
    elif name=="cancelled":expected="cancelled"
    elif name=="close_failure":responses["ATPC"]="?";expected="OSError"
    elif name=="unsupported":prefixes=["6181"];expected="ValueError"
    elif name=="low_voltage":responses["ATRV"]="11.0V";expected="voltage_unconfirmed"
    elif name=="protocol_mismatch":responses["ATDPN"]="6";expected="protocol_mismatch"
    elif name=="init_failure":responses["ATFI"]="BUS INIT: ERROR";expected="init_not_confirmed"
    elif name!="normal":raise ValueError("Unknown scenario")
    t=SimTransport(responses)
    with TemporaryDirectory() as d:
        p=Path(d)/"ecu.xml";p.write_text(xml);log=p.with_suffix(".jsonl")
        try:actual=reads.capture("SIM",0,log,p,None,"x65","7A",old,prefixes,read_dtc=dtc,confirmed=True,
                                 factory=lambda *a:t,delay=lambda _:None,kind="simulation",
                                 cancelled=lambda:name=="cancelled" and "2180" in t.commands)
        except (ValueError,OSError) as exc:actual=type(exc).__name__
        rows=[json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    valid=actual==expected
    if name in ("mismatch","unsupported"):valid=valid and not t.commands and not rows
    else:valid=valid and t.closed and t.commands[-1]=="ATPC"
    if name in ("mismatch","unsupported","changed_identity","cancelled","init_failure","low_voltage","protocol_mismatch"):valid=valid and "21A0" not in t.commands and "17FF00" not in t.commands
    if name in ("negative","no_data","wrong_source","bad_checksum","truncated"):valid=valid and "17FF00" not in t.commands
    if name in ("low_voltage","protocol_mismatch"):valid=valid and "ATFI" not in t.commands and "2180" not in t.commands
    if name=="normal":
        decoded=[r["result"] for r in rows if r["event"]=="decoded"]
        valid=valid and len(decoded)==2 and decoded[0]["values"][0]["value"]==128 and decoded[1]["decoded_count"]==1 and not decoded[1]["fault_memory_complete_verified"]
    return {"scenario":"oem_read_"+name,"kind":"simulation","hardware_access":False,"passed":valid,"actual":actual,"expected":expected,"commands":t.commands}

def run_all():
    return [run(n) for n in ("normal","mismatch","changed_identity","negative","no_data","wrong_source","bad_checksum","truncated","cancelled","close_failure","unsupported","init_failure","low_voltage","protocol_mismatch")]
