"""Versioned offline regression evidence; never a vehicle diagnosis."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from . import __version__, simulator, virtual_vehicle, virtual_sources, adapter_lab, combined_lab, kwp_lab, reference_lab, identity_lab, ddt_lab, renault_read_lab, multi_ecu_lab, stream_lab, dataset_lab, protocol_lab, scan_lab, dynamic_lab, hypothesis_lab, knowledge_lab, document_lab, multibrand_lab, unified_lab, obd_extended_lab, obd_status_lab, obd_more_lab, obd_workbench_lab, oem_workshop_lab, workshop_flow_lab, network_lab, combination_lab, exploration_lab

SCHEMA="jodiag.test_report.v1"

def fingerprint():
    root=Path(__file__).parent
    h=hashlib.sha256()
    for path in sorted(root.glob("*.py")):
        h.update(path.name.encode()+b"\0"+path.read_bytes()+b"\0")
    return h.hexdigest()

def suite_id():
    return "communication-and-virtual-v1"

def build():
    rows=simulator.run_all()+virtual_vehicle.run_all()+virtual_sources.run_all()+adapter_lab.run_all()+combined_lab.run_all()+kwp_lab.run_all()+reference_lab.run_all()+identity_lab.run_all()+ddt_lab.run_all()+renault_read_lab.run_all()+multi_ecu_lab.run_all()+stream_lab.run_all()+dataset_lab.run_all()+protocol_lab.run_all()+scan_lab.run_all()+dynamic_lab.run_all()+hypothesis_lab.run_all()+knowledge_lab.run_all()+document_lab.run_all()+multibrand_lab.run_all()+unified_lab.run_all()+obd_extended_lab.run_all()+obd_status_lab.run_all()+obd_more_lab.run_all()+obd_workbench_lab.run_all()+oem_workshop_lab.run_all()+workshop_flow_lab.run_all()+network_lab.run_all()+combination_lab.run_all()+exploration_lab.run_all()
    return {"schema":SCHEMA,"kind":"simulation","created_utc":datetime.now(timezone.utc).isoformat(),
            "version":__version__,"source_sha256":fingerprint(),"suite":suite_id(),
            "scenarios":rows,"passed":sum(r["passed"] is True for r in rows),"total":len(rows),
            "hardware_access":False}

def validate(report):
    if not isinstance(report,dict) or report.get("schema")!=SCHEMA or report.get("kind")!="simulation" or report.get("hardware_access") is not False:
        raise ValueError("Not a JoDiag simulation report")
    if not isinstance(report.get("source_sha256"),str) or not re.fullmatch(r"[a-f0-9]{64}",report["source_sha256"]):
        raise ValueError("Missing source fingerprint")
    rows=report.get("scenarios")
    if not isinstance(rows,list) or not 1<=len(rows)<=1000:raise ValueError("Invalid scenario list")
    names=set()
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get("scenario"),str) or not r["scenario"] or r["scenario"] in names or type(r.get("passed")) is not bool:
            raise ValueError("Invalid or duplicate scenario")
        if r.get("kind")!="simulation" or r.get("hardware_access") is not False:
            raise ValueError("Unexpected scenario provenance")
        names.add(r["scenario"])
    if report.get("total")!=len(rows) or report.get("passed")!=sum(r["passed"] for r in rows):
        raise ValueError("Inconsistent report totals")
    return report

def load(path):
    p=Path(path)
    if p.stat().st_size>8*1024*1024:raise ValueError("Report too large")
    return validate(json.loads(p.read_text(encoding="utf-8-sig")))

def save(path,report):
    validate(report)
    p=Path(path)
    if p.suffix.lower()!=".json":raise ValueError("Use JSON report")
    with p.open("x",encoding="utf-8") as f:json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    return p

def compare(before,after):
    a=validate(before);b=validate(after)
    if a.get("suite")!=b.get("suite"):raise ValueError("Different simulation suite revisions")
    old={r["scenario"]:r["passed"] for r in a["scenarios"]}
    new={r["scenario"]:r["passed"] for r in b["scenarios"]}
    return {"before_source":a["source_sha256"],"after_source":b["source_sha256"],
            "regressions":sorted(k for k in old.keys()&new.keys() if old[k] and not new[k]),
            "improvements":sorted(k for k in old.keys()&new.keys() if not old[k] and new[k]),
            "added":sorted(new.keys()-old.keys()),"removed":sorted(old.keys()-new.keys()),
            "unchanged":sorted(k for k in old.keys()&new.keys() if old[k]==new[k]),
            "note":"Simulation pass/fail comparison, not hardware qualification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path);p.add_argument("--compare",type=Path)
    a=p.parse_args()
    report=build()
    if a.out:save(a.out,report)
    result=compare(load(a.compare),report) if a.compare else report
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if report["passed"]==report["total"] else 1
if __name__=="__main__":raise SystemExit(main())
