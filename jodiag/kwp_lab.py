"""Simulated KWP generic OBD responses, no physical access."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import kwp_live
from .simulator import SimTransport
from .telemetry import obd_series
from .dtc_info import summarize

def frame(payload,ecu=0x10):
    data=bytes.fromhex(payload)
    raw=bytes((0x80+len(data),0xF1,ecu))+data
    return (raw+bytes((sum(raw)&255,))).hex(" ").upper()

def run(name):
    protocol="slow" if name=="slow" else "fast"
    replies={c:"OK" for c in kwp_live.SETUP+("ATSW00","ATPC",kwp_live.PROTOCOLS[protocol])}
    replies.update({"0100":"BUS INIT: ...OK\r"+frame("41 00 08 18 00 00"),
                    "010C":frame("41 0C 0C 80"),"03":frame("43 01 33")})
    expected="ok"
    if name=="no_data":replies["0100"]="NO DATA";expected="NO DATA"
    elif name=="bad_checksum":replies["010C"]=replies["010C"][:-2]+"00";expected="ValueError"
    elif name=="negative":replies["010C"]=frame("7F 01 11");expected="negative_response"
    elif name=="slow_init_failure":protocol="slow";replies["ATTP4"]="OK";replies["0100"]="BUS INIT: ...ERROR";expected="BUS INIT: ...ERROR"
    elif name=="cancelled":expected="cancelled"
    t=SimTransport(replies)
    with TemporaryDirectory() as d:
        p=Path(d)/"kwp.jsonl"
        try:
            actual=kwp_live.capture("SIM",0,p,protocol,("010C",),confirmed=True,read_dtc=True,
                                    factory=lambda *args:t,delay=lambda _:None,
                                    cancelled=lambda:name=="cancelled" and "0100" in t.commands)
        except (ValueError,OSError) as exc:actual=type(exc).__name__
        rows=kwp_live.replay(p) if p.exists() else []
    # Remove nondeterministic timestamps from evidence.
    rows=[{k:v for k,v in r.items() if k not in ("elapsed_s","time_unix_s")} for r in rows]
    valid=actual==expected and t.closed and t.commands[-1]=="ATPC"
    if expected=="ok":
        valid=valid and [v for s in obd_series(rows) for _,v in s.points]==[800] and summarize(rows)[0]["codes"][0]["code"]=="P0133"
    if name in ("no_data","slow_init_failure","cancelled"):
        valid=valid and "03" not in t.commands and "010C" not in t.commands
    return {"scenario":"kwp_"+name,"kind":"simulation","hardware_access":False,"passed":valid,
            "expected":expected,"actual":actual,"commands":t.commands,"transactions":len(rows)}

def run_all():
    return [run(n) for n in ("fast","slow","no_data","bad_checksum","negative","slow_init_failure","cancelled")]
