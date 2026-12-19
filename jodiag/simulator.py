"""Deterministic offline diagnostic regression scenarios. Never opens a device."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from .elm_probe import COMMANDS, probe
from .live import SETUP, replay_recording
from .live_run import capture
from .dtc_info import summarize
from .telemetry import obd_series

BASE={**{c:"OK" for c in SETUP},"ATCFC1":"OK",
      "0100":"7E8 06 41 00 08 18 00 00",
      "010C":"7E8 04 41 0C 0C 80",
      "03":"7E8 04 43 01 01 33"}
SCENARIOS={
    "normal":({},False,"ok"),
    "multi_ecu":({"010C":"7E8 04 41 0C 0C 80\r7E9 04 41 0C 0D 48"},False,"ok"),
    "multiframe":({"03":"7E8 10 08 43 03 01 33 03 00\r7E8 21 05 62"},True,"ok"),
    "no_data":({"010C":"NO DATA"},False,"NO DATA"),
    "negative":({"010C":"7E8 03 7F 01 11"},False,"negative_response"),
    "wrong_pid":({"010C":"7E8 03 41 05 50"},False,"ValueError"),
    "truncated":({"03":"7E8 10 08 43 03 01 33 03 00"},True,"ValueError"),
    "setup_rejected":({"ATTP6":"?"},False,"OSError"),
    "unsupported_pid":({"0100":"7E8 06 41 00 00 00 00 00"},False,"unsupported_pid"),
    "disconnect":({"010C":None},False,"OSError"),
    "cancelled":({},False,"cancelled"),
}

class SimTransport:
    def __init__(self,replies):
        self.replies=replies
        self.commands=[];self.buffer=b"";self.closed=False;self.disconnected=False
    def __enter__(self):return self
    def __exit__(self,*exc):self.closed=True
    def reset_input_buffer(self):
        if self.buffer:raise OSError("Unconsumed simulated data")
    def write(self,data):
        if self.closed:raise OSError("Closed simulated adapter")
        cmd=data.decode("ascii").removesuffix("\r")
        if cmd not in self.replies:raise ValueError("Unexpected simulated command")
        self.commands.append(cmd)
        reply=self.replies[cmd]
        self.disconnected=reply is None
        self.buffer=b"" if reply is None else reply.encode("ascii")+b"\r>"
        return len(data)
    def read(self,n):
        if self.disconnected:raise OSError("Simulated disconnect")
        result,self.buffer=self.buffer[:min(n,3)],self.buffer[min(n,3):]
        return result

def run(name):
    overrides,multiframe,expected=SCENARIOS[name]
    t=SimTransport({**BASE,**overrides})
    with TemporaryDirectory(prefix="jodiag-simulation-") as directory:
        path=Path(directory)/"temporary.jsonl"
        try:
            outcome=capture("SIM",0,path,("010C",),confirmed=True,read_dtc=True,
                            multiframe=multiframe,factory=lambda *args:t,
                            cancelled=lambda:name=="cancelled" and "0100" in t.commands,
                            delay=lambda _:None)
        except (ValueError,OSError) as exc:outcome=type(exc).__name__
        rows=replay_recording(path) if path.exists() else []
    # Only summary leaves temporary storage; not accepted as a real report.
    return {"kind":"simulation","scenario":name,"expected":expected,"actual":outcome,
            "passed":outcome==expected and t.closed,
            "commands":t.commands,"transactions":len(rows),
            "dtc_observations":summarize(rows),"measurement_channels":len(obd_series(rows)),
            "hardware_access":False}

def run_all():return [run(name) for name in SCENARIOS]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scenario",choices=sorted(SCENARIOS))
    a=p.parse_args()
    rows=[run(a.scenario)] if a.scenario else run_all()
    print(json.dumps(rows,ensure_ascii=False,indent=2))
    return 0 if all(r["passed"] for r in rows) else 1
if __name__=="__main__":raise SystemExit(main())
