"""Synthetic advanced OBD captures, no real VIN or hardware."""
from pathlib import Path
from tempfile import TemporaryDirectory
from . import obd_extended as e,obd_status_lab as lab
from .kwp_lab import frame
from .simulator import SimTransport
VIN="TEST0000000000001"

def fixture(proto):
    kwp=proto in "45"
    q="7E8" if proto in "68" else "18DAF110"
    def wrap(p):
        b=bytes.fromhex(p) if isinstance(p,str) else p
        if kwp:return frame(b.hex(" "),ecu=0x7a)
        if len(b)<=7:return q+" "+(bytes([len(b)])+b).hex(" ").upper()
        n=len(b);parts=[bytes([0x10|(n>>8),n&255])+b[:6]]
        for i,k in enumerate(range(6,n,7),1):parts.append(bytes([0x20|(i&15)])+b[k:k+7])
        return "\n".join(q+" "+x.hex(" ").upper() for x in parts)
    f={**lab.fixture(proto),"0100":wrap("41 00 88 11 20 01"),
        "0600":wrap("46 00 80 00 00 00"),
        "0601":wrap("46 01 81 00 64 00 32" if kwp else "46 01 81 24 00 64 00 32 00 C8"),
        "0900":wrap("49 00 40 00 00 00" if not kwp else "49 00 C0 00 00 00")}
    if kwp:
        b=b"\0"*3+VIN.encode()
        f.update({"0901":wrap("49 01 05"),"0902":"\n".join(wrap(bytes([0x49,2,i+1])+b[4*i:4*i+4]) for i in range(5)),
                  "0113":wrap("41 13 01"),"050001":wrap("45 00 01 80 00 00 00"),"050101":wrap("45 01 01 80 20 00")})
    else:f["0902"]=wrap(b"\x49\x02\x01"+VIN.encode())
    return f

def run_all():
    rows=[]
    with TemporaryDirectory() as d:
        for proto in "456789":
            t=SimTransport(fixture(proto))
            r=e.capture("SIM",0,Path(d)/(proto+".jsonl"),proto,confirmed=True,advanced=True,factory=lambda *a:t,delay=lambda _:None,kind="simulation")
            a=r["advanced_status"]["responses"]
            first=lambda cmd:next(iter(a[cmd].values()))
            passed=(first("0902")["vin"]==VIN and t.closed and t.commands[-1]=="ATPC" and
                    (first("050101")["test_data_hex"]=="802000" if proto in "45" else first("0601")["tests"][0]["within_limits"]))
            rows.append({"scenario":"obd_more_"+proto,"kind":"simulation","hardware_access":False,"passed":passed})
    return rows
