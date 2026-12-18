"""Explicit, adapter-only ELM/Vgate probe. No vehicle requests or session init."""
import argparse
import json
import re
import time

# Only local adapter information. No arbitrary command passthrough.
COMMANDS=("ATI","STDI","VTVERS","ATRV")
MAX_REPLY=4096

def query(transport,command,*,timeout=3.0,clock=time.monotonic):
    if command not in COMMANDS:
        raise ValueError("Adapter-information command not allowed")
    return _exchange(transport,command,timeout=timeout,clock=clock)

def _exchange(transport,command,*,timeout=3.0,clock=time.monotonic):
    """Internal transport primitive; callers must enforce command policy."""
    if not 0<timeout<=10:raise ValueError("Invalid timeout")
    transport.reset_input_buffer()
    payload=(command+"\r").encode("ascii")
    if transport.write(payload)!=len(payload):
        raise OSError("Incomplete serial write")
    deadline=clock()+timeout
    raw=bytearray()
    while clock()<deadline:
        chunk=transport.read(64)
        raw.extend(chunk)
        if len(raw)>MAX_REPLY:raise ValueError("Oversized adapter reply")
        if b">" in raw:
            return parse_body(bytes(raw),command)
    raise TimeoutError("Adapter prompt not received")

def parse_body(raw,command):
    if len(raw)>MAX_REPLY or b">" not in raw:raise ValueError("Invalid adapter reply")
    body,_,tail=raw.partition(b">")
    if tail.strip():raise ValueError("Unexpected trailing serial data")
    text=body.decode("ascii",errors="strict")
    lines=[s.strip() for s in text.replace("\r","\n").splitlines() if s.strip()]
    if lines and lines[0].replace(" ","").upper()==command:lines.pop(0)
    if not lines:raise ValueError("Empty adapter reply")
    return "\n".join(lines)

def probe(transport):
    return summarize({c:query(transport,c) for c in COMMANDS})

def summarize(replies):
    voltage=None
    raw=replies["ATRV"]
    if re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]+)?V",raw):voltage=float(raw[:-1])
    elif raw not in ("--.-V","?","NO DATA"):
        raise ValueError("Unrecognized adapter voltage response")
    return {"adapter_identity":replies["ATI"],"device_identity":replies["STDI"],
            "firmware":replies["VTVERS"],"voltage_v":voltage,
            "voltage_raw":raw,"vehicle_requests_sent":0,
            "note":"Adapter-reported voltage, not an independently calibrated measurement."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",required=True)
    p.add_argument("--baud",type=int,choices=[38400,115200,500000],default=115200)
    a=p.parse_args()
    try:
        import serial
    except ImportError:
        p.error("pyserial is required in the selected Python environment")
    with serial.Serial(a.port,a.baud,timeout=0.1,write_timeout=1,rtscts=False,dsrdtr=False) as t:
        print(json.dumps(probe(t),indent=2))
if __name__=="__main__":main()
