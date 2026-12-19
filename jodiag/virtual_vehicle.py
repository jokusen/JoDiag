"""Deterministic virtual OBD vehicles through the real capture/replay pipeline."""
from pathlib import Path
from tempfile import TemporaryDirectory
from .simulator import SimTransport,BASE
from .live_run import capture
from .live import replay_recording
from .telemetry import obd_series
from .quality import inspect

# Deliberately synthetic models, not a Renault or other OEM digital twin.
MODELS={
    "petrol_warmup":{"rpm":[800,850,1100,1400,900,800],"temp":[20,25,30,35,40,45],"expected":"ok"},
    "petrol_sensor_jump":{"rpm":[800,850,1100,1400,900,800],"temp":[20,25,120,35,40,45],"expected":"ok"},
    "petrol_link_loss":{"rpm":[800,850,1100,1400,900,800],"temp":[20,25,None,35,40,45],"expected":"OSError"},
}
class VirtualTransport(SimTransport):
    def __init__(self,model):
        super().__init__({**BASE,"0105":"","0100":"7E8 06 41 00 08 18 00 00"})
        self.model=model;self.counts={"010C":0,"0105":0}
    def write(self,data):
        command=data.decode("ascii").removesuffix("\r")
        if command in self.counts:
            idx=self.counts[command];self.counts[command]+=1
            value=self.model["rpm" if command=="010C" else "temp"][idx]
            if value is None:reply=None
            elif command=="010C":reply=f"7E8 04 41 0C {value*4:04X}" ;reply=reply[:-2]+" "+reply[-2:]
            else:reply=f"7E8 03 41 05 {value+40:02X}"
            self.replies[command]=reply
        return super().write(data)

def run(name, *, transport_factory=VirtualTransport):
    model=MODELS[name];t=transport_factory(model)
    with TemporaryDirectory(prefix="jodiag-virtual-") as directory:
        path=Path(directory)/"temporary.jsonl"
        try:
            outcome=capture("SIM",0,path,("010C","0105"),len(model["rpm"]),confirmed=True,
                            factory=lambda *args:t,delay=lambda _:None)
        except (ValueError,OSError) as exc:outcome=type(exc).__name__
        rows=replay_recording(path) if path.exists() else []
    # Simulation clock is request index, not the execution speed of the computer.
    rows=[{k:v for k,v in r.items() if k not in ("elapsed_s","time_unix_s")} for r in rows]
    series=obd_series(rows)
    temp=next((s for s in series if s.unit=="°C"),None)
    findings=inspect(temp, max_step=30) if temp else {"observations":[]}
    expected_jump=name=="petrol_sensor_jump"
    jump=any(x["kind"]=="step_above_configured_limit" for x in findings["observations"])
    missing=any(x["kind"]=="missing" for x in findings["observations"])
    actual_rpm=next((s for s in series if s.unit=="U/min"),None)
    expected_rpm=model["rpm"][:3] if name=="petrol_link_loss" else model["rpm"]
    expected_temp=model["temp"][:3] if name=="petrol_link_loss" else model["temp"]
    passed=(temp is not None and [v for _,v in temp.points]==expected_temp and outcome==model["expected"] and t.closed and jump==expected_jump and missing==(name=="petrol_link_loss")
            and actual_rpm is not None and [v for _,v in actual_rpm.points]==expected_rpm)
    return {"kind":"simulation","scenario":name,"expected":model["expected"],"actual":outcome,"passed":passed,
            "hardware_access":False,"findings":findings,
            "series":[{"label":s.label,"unit":s.unit,"axis":"Simulierter Abfrageindex","points":[list(p) for p in s.points]} for s in series]}
def run_all():return [run(name) for name in MODELS]
