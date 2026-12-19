"""Synthetic passive CAN streams with interleaved ISO-TP and data loss."""
from tempfile import TemporaryDirectory
from pathlib import Path
from . import can_stream,signal_profiles

def run(name):
    lines=["(1.000) can0 7E8#1009621234006400","(1.010) can0 7E9#03620102","(1.020) can0 7E8#21010203"]
    expected={"complete":2,"issues":0}
    if name=="wrong_sequence":lines[-1]=lines[-1].replace("#21","#22");expected={"complete":1,"issues":1}
    elif name=="incomplete":lines.pop();expected={"complete":1,"issues":1}
    elif name=="timeout":lines[-1]=lines[-1].replace("1.020","2.020");expected={"complete":1,"issues":2}
    elif name=="other_bus":lines[-1]=lines[-1].replace("can0","can1");expected={"complete":1,"issues":1}
    elif name=="interleaved_multi":
        lines=["(1.000) can0 7E8#1009621234006400","(1.010) can0 7E9#100962010200C800","(1.020) can0 7E8#21010203","(1.030) can0 7E9#21040506"]
    elif name!="normal":raise ValueError("Unknown scenario")
    with TemporaryDirectory() as d:
        p=Path(d)/"can.log";p.write_text("\n".join(lines))
        s=can_stream.load(p,kind="simulation")
        r=can_stream.responses(s,"can0",["7E8","7E9"],max_gap_s=.5)
    actual={"complete":len(r["responses"]),"issues":len(r["issues"])}
    return {"scenario":"stream_"+name,"kind":"simulation","hardware_access":False,"passed":actual==expected and not r["request_association_verified"],"actual":actual,"expected":expected}
def run_all():return [run(n) for n in ("normal","wrong_sequence","incomplete","timeout","other_bus","interleaved_multi")]
