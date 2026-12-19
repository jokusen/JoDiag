"""End-to-end offline synthetic evidence, common data and observation criteria."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from . import datasets,dataset_rules,evidence_bundle

def run(name):
    if name not in ("normal","outlier","missing","gap","unconfirmed","roundtrip"):raise ValueError("Unknown scenario")
    values=[1,1.5,2];times=[0,1,2];expected="no_configured_observation"
    if name=="outlier":values[-1]=3;expected="observations_present"
    elif name=="missing":values[1]=None;expected="not_evaluable"
    elif name=="gap":times[-1]=5;expected="not_evaluable"
    elif name=="unconfirmed":expected="not_evaluable"
    data={"schema":"jodiag.measure.v1","source":"synthetic instrument","kind":"simulation","calibration_status":"not_applicable","channels":{"voltage":"V"},
          "samples":[{"time_s":t,"voltage":v} for t,v in zip(times,values)]}
    profile={"schema":"jodiag.dataset_rules.v1","kind":"simulation","source_format":"external_measure","source":"synthetic limits","conditions":"synthetic test",
        "rules":[{"label":"voltage","unit":"V","axis":"Zeit [s]","lower":0,"upper":2.5,"max_step":None,"flat_samples":None,"min_samples":3,"max_gap":1.1}]}
    with TemporaryDirectory() as d:
        p=Path(d)/"original.json";p.write_text(json.dumps(data))
        converted=datasets.convert(p,"external_measure",kind="simulation")
        q=datasets.save(p.with_name("derived.json"),converted)
        reloaded=datasets.load(q)
        r=dataset_rules.evaluate(reloaded,profile,conditions_confirmed=name!="unconfirmed")
        actual=r["findings"][0]["status"]
        restore_ok=True
        if name=="roundtrip":
            bundle=p.with_suffix(".zip");evidence_bundle.create(bundle,[p,q],confirmed=True)
            v=evidence_bundle.restore_check(bundle);restore_ok=v["temporary_restore_verified"] and v["restored_files"]==2 and not v["external_backup_verified"]
    return {"scenario":"dataset_"+name,"kind":"simulation","hardware_access":False,"passed":actual==expected and reloaded==converted and restore_ok and not r["repair_verified"],
            "actual":actual,"expected":expected}
def run_all():return [run(n) for n in ("normal","outlier","missing","gap","unconfirmed","roundtrip")]
