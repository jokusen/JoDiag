"""Synthetic passive industrial and diagnostic protocol scenarios."""
from tempfile import TemporaryDirectory
from pathlib import Path
from . import j1939,can_stream,diagnostic_payload

def run(name):
    expected="ok";actual="ok"
    if name=="industrial_warmup":
        lines=["(1) can0 0CF00400#FF00640019FFFFFF","(1.1) can0 18FEEE00#50FFFFFFFFFFFFFF","(1.2) can0 18FEEF00#FFFFFF50FFFFFFFF","(1.3) can0 18FEF700#FFFFFFFFF000FFFF","(2) can0 18FEEE00#7DFFFFFFFFFFFFFF","(3) can0 18FEEE00#FEFFFFFFFFFFFFFF"]
        with TemporaryDirectory() as d:
            p=Path(d)/"synthetic.log";p.write_text("\n".join(lines))
            channels,v=j1939.analyze(can_stream.load(p,kind="simulation"),"can0")
        found={s.label.rsplit(" ",1)[-1]:[y for _,y in s.points] for s in channels}
        if found!={"100":[320],"110":[40,85,None],"168":[12],"190":[800],"513":[-25]} or v["issues"]:
            actual="incorrect_channels"
    elif name.startswith("uds_"):
        q="19 02 FF";r="59 02 0C 12 34 56 04"
        if name=="uds_negative":r="7F 19 12";expected="negative_response"
        elif name=="uds_truncated":r="59 02 FF 12";expected="ValueError"
        elif name!="uds_status":raise ValueError("Unknown scenario")
        try:
            v=diagnostic_payload.decode("uds",q,r);actual=v["status"]
            if name=="uds_status" and (v["records"][0]["status_bits"]["pending"] is not True or v["records"][0]["status_bits"]["test_failed"] is not None):actual="incorrect_status"
        except ValueError:actual="ValueError"
    else:
        lines=["(1) can0 18ECFF00#200A0002FFCAFE00","(1.1) can0 18EBFF00#0100FF6E03050A6F","(1.2) can0 18EBFF00#02000301FFFFFFFF"]
        if name=="bam_incomplete":lines.pop();expected="incomplete_bam"
        elif name=="bam_sequence":lines[-1]=lines[-1].replace("#02","#03");expected="bam_sequence_or_length"
        elif name=="bam_two_sources":
            lines.insert(1,"(1.01) can0 18FECA01#00FF00000000FFFF")
        elif name!="bam_normal":raise ValueError("Unknown scenario")
        with TemporaryDirectory() as d:
            p=Path(d)/"synthetic.log";p.write_text("\n".join(lines))
            _,v=j1939.analyze(can_stream.load(p,kind="simulation"),"can0")
        if v["issues"]:actual=v["issues"][0]["reason"]
        elif len(v["dm1"])!=(2 if name=="bam_two_sources" else 1):actual="wrong_count"
        elif any(x["fault_memory_complete_verified"] for x in v["dm1"]):actual="false_verdict"
    return {"scenario":"protocol_"+name,"kind":"simulation","hardware_access":False,"passed":actual==expected,"actual":actual,"expected":expected}
def run_all():return [run(n) for n in ("uds_status","uds_negative","uds_truncated","bam_normal","bam_incomplete","bam_sequence","bam_two_sources","industrial_warmup")]
