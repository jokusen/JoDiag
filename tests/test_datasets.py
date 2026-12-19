import copy
import json
from pathlib import Path
import tempfile
import unittest
from jodiag import datasets,dataset_rules,evidence_bundle,measure_compare

def fixture():
    return {"schema":"jodiag.measure.v1","source":"synthetic instrument","kind":"simulation","calibration_status":"not_applicable","channels":{"voltage":"V"},
            "samples":[{"time_s":0,"voltage":1},{"time_s":1,"voltage":2},{"time_s":2,"voltage":3}]}
def rules():
    return {"schema":"jodiag.dataset_rules.v1","kind":"simulation","source_format":"external_measure","source":"synthetic criteria","conditions":"synthetic test",
            "rules":[{"label":"voltage","unit":"V","axis":"Zeit [s]","lower":0,"upper":2.5,"max_step":None,"flat_samples":None,"min_samples":3,"max_gap":1.1}]}
class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.p=self.root/"measure.json";self.p.write_text(json.dumps(fixture()))
    def test_roundtrip(self):
        d=datasets.convert(self.p,"external_measure",kind="simulation")
        path=datasets.save(self.root/"derived.json",d)
        self.assertEqual(d,datasets.load(path))
        self.assertEqual(datasets.summary(d)["channels"][0]["max"],3)
        with self.assertRaises(FileExistsError):datasets.save(path,d)
        with self.assertRaises(ValueError):datasets.convert(self.p,"external_measure",kind="recorded")
    def test_rules(self):
        d=datasets.convert(self.p,"external_measure",kind="simulation")
        r=dataset_rules.evaluate(d,rules(),conditions_confirmed=True)
        self.assertEqual(r["findings"][0]["status"],"observations_present")
        self.assertFalse(r["repair_verified"])
        self.assertEqual(dataset_rules.evaluate(d,rules())["findings"][0]["status"],"not_evaluable")
        d["channels"][0]["points"][1][1]=None
        self.assertEqual(dataset_rules.evaluate(d,rules(),conditions_confirmed=True)["findings"][0]["status"],"not_evaluable")
    def test_axis_invalid(self):
        d=datasets.convert(self.p,"external_measure",kind="simulation")
        d["channels"][0]["points"][1][0]=-1
        with self.assertRaises(ValueError):datasets.validate(d)
    def test_isolated_restore(self):
        p=self.root/"bundle.zip";evidence_bundle.create(p,[self.p],confirmed=True)
        before=self.p.read_bytes();r=evidence_bundle.restore_check(p)
        self.assertTrue(r["temporary_restore_verified"]);self.assertFalse(r["external_backup_verified"])
        self.assertEqual(self.p.read_bytes(),before)
    def test_two_anchors(self):
        rows=[{"command":"010C","elapsed_s":t,"records":[{"ecu":"7A","status":"ok","label":"RPM","unit":"rpm","value":800}]} for t in (2,3.01,4.02)]
        opts={"obd_kind":"simulation","obd_anchor_s":2,"measure_anchor_s":0,"anchor_note":"synthetic two events","confirmed":True}
        d=fixture();s,m=measure_compare.prepare(rows,d,**opts,second_anchor=(4.02,2))
        self.assertAlmostEqual(m["time_scale"],1.01)
        self.assertAlmostEqual(s[1].points[-1][0],4.02)
        self.assertFalse(m["clock_drift_verified"])
        for anchor in ((2,2),(4,0),(4,1),(5,2)):
            with self.assertRaises(ValueError):measure_compare.prepare(rows,d,**opts,second_anchor=anchor)
    def test_qualitylab_dataset_scenarios(self):
        from jodiag.dataset_lab import run_all
        self.assertTrue(all(x["passed"] for x in run_all()))
