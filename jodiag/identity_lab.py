"""Synthetic identification sessions, fixed responses, no hardware."""
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from . import renault_ident_live as live,kwp_live
from .kwp_lab import frame
from .simulator import SimTransport

XML='<xml><Target Name="Synthetic"><Projects><x65/></Projects><Function Name="Synthetic" Address="122"/><K BaudRate="10400"><KWP><FastInit/></KWP></K><Requests><Request Name="Synthetic identity"><Sent><SentBytes>2180</SentBytes></Sent><Received MinBytes="26"/></Request></Requests></Target></xml>'
def payload():
    b=bytearray(26);b[:2]=bytes.fromhex("6180");b[7]=4;b[8:11]=b"ABC";b[16:20]=bytes.fromhex("00257308");return b.hex()
def run(name):
    responses={c:"OK" for c in kwp_live.SETUP+("ATTP5","ATSW00","ATSH817AF1","ATFI","ATPC")}
    responses["2180"]=frame(payload(),ecu=0x7a)
    expected="candidate_identifiers";xml=XML
    if name=="negative":responses["2180"]=frame("7F 21 11",ecu=0x7a);expected="negative_response"
    elif name=="bad_source":responses["2180"]=frame(payload(),ecu=0x6e);expected="ValueError"
    elif name=="bad_checksum":responses["2180"]=responses["2180"][:-2]+f"{(int(responses['2180'][-2:],16)^1):02X}";expected="ValueError"
    elif name=="init_failure":responses["ATFI"]="BUS INIT: ERROR";expected="init_not_confirmed"
    elif name=="no_data":responses["2180"]="NO DATA";expected="no_identification"
    elif name=="no_definition":xml=XML.replace("2180","2181");expected="ValueError"
    elif name=="cancelled":expected="cancelled"
    elif name=="close_failure":responses["ATPC"]="?";expected="OSError"
    elif name!="normal":raise ValueError("Unknown scenario")
    t=SimTransport(responses)
    with TemporaryDirectory() as d:
        p=Path(d)/"ecu.xml";p.write_text(xml)
        log=p.with_suffix(".jsonl")
        try:actual=live.capture("SIM",0,log,p,None,"x65","7A",confirmed=True,
                               factory=lambda *args:t,cancelled=lambda:name=="cancelled" and "ATFI" in t.commands)
        except (ValueError,OSError) as exc:actual=type(exc).__name__
        rows=[json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    valid=actual==expected
    if name=="no_definition":valid=valid and not t.commands and not rows
    else:valid=valid and t.closed and t.commands[-1]=="ATPC" and t.commands.count("2180")<=1
    if name in ("init_failure","cancelled"):valid=valid and "2180" not in t.commands
    if name=="normal":valid=valid and rows[-2]["result"]["software"]=="0025"
    return {"scenario":"identity_"+name,"kind":"simulation","hardware_access":False,"passed":valid,
            "expected":expected,"actual":actual,"commands":t.commands}

def run_all():
    return [run(n) for n in ("normal","negative","bad_source","bad_checksum","init_failure","no_data","no_definition","cancelled","close_failure")]
