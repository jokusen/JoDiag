import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from jodiag import canze_catalog,oem_dtc,quality,test_report,virtual_vehicle,virtual_sources
from jodiag.telemetry import Series

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/"catalog.csv"
    def test_variant_and_exclusions(self):
        self.p.write_text(
            "# format\n,130,44,55,1,0,0,Nm,,,02,Torque\n"
            ",7BB,24,39,0.1,0,1,V,220123,620123,02,Voltage\n"
            ",7BB,0,0,1,0,0,,14FFFFFF,54FFFFFF,ff,Clear\n"
            ",186,40,49,1,0,0,%,,,20,Pedal\n"
            ",800,0,0,1,0,0,V,,,ff,Virtual\n",encoding="utf-8")
        r=canze_catalog.load(self.p,"Q210")
        self.assertEqual(len(r["definitions"]),2)
        self.assertEqual(r["definitions"][1]["sid"],"7bb.620123.24")
        self.assertEqual(r["skipped"],{"non_read_or_unpaired":1,"other_variant":1,"virtual_field":1})
        self.assertNotIn("14FFFFFF",json.dumps(r))
        self.assertNotIn("request",r["definitions"][1])
        self.assertEqual(len(r["sha256"]),64)
        self.assertEqual(len(canze_catalog.load(self.p,"R240")["definitions"]),1)
    def test_explicit_scope_and_ambiguity(self):
        self.p.write_text(",130,44,55,1,0,0,Nm,,,ff,Torque\n,130,44,55,1,0,0,Nm,,,ff,Torque\n")
        r=canze_catalog.load(self.p,"Q210")
        self.assertEqual(r["ambiguous_sids"],["130.44"])
        self.assertEqual(canze_catalog.match(r,[{"sid":"130.44","name":"Torque","unit":"Nm"}])[0]["status"],"ambiguous")
        with self.assertRaises(ValueError):canze_catalog.load(self.p,"2014")
    def test_oem_local_lookup(self):
        p=Path(__file__).resolve().parents[1]/"examples/oem-dtc.example.json"
        d=oem_dtc.load(p)
        self.assertEqual(oem_dtc.lookup(d,d["scope"],"DF001")["status"],"source_definition")
        self.assertEqual(oem_dtc.lookup(d,{**d["scope"],"revision":"other"},"DF001")["status"],"scope_mismatch")
        self.assertEqual(oem_dtc.lookup(d,d["scope"],"DF999")["status"],"unknown")
    def test_oem_duplicate_rejected(self):
        d=oem_dtc.load(Path(__file__).resolve().parents[1]/"examples/oem-dtc.example.json")
        d["entries"]*=2;self.p.write_text(json.dumps(d))
        with self.assertRaises(ValueError):oem_dtc.load(self.p)

class QualityTests(unittest.TestCase):
    def test_configured_rules_and_gap(self):
        s=Series("T","C","index",((0,20),(1,20),(2,20),(3,None),(4,100),(5,30)))
        r=quality.inspect(s,upper=80,max_step=40,flat_samples=3)
        self.assertEqual([x["kind"] for x in r["observations"]],["constant_run","missing","outside_configured_range","step_above_configured_limit"])
    def test_default_only_missing(self):
        s=Series("T","C","index",((0,20),(1,None),(2,200)))
        self.assertEqual([x["kind"] for x in quality.inspect(s)["observations"]],["missing"])
    def test_invalid_rules_and_axis(self):
        s=Series("T","C","index",((0,20),))
        for kw in ({"lower":10,"upper":1},{"max_step":-1},{"flat_samples":True},{"upper":float("nan")}):
            with self.assertRaises(ValueError):quality.inspect(s,**kw)
        with self.assertRaises(ValueError):quality.inspect(Series("T","C","index",((1,1),(0,1))))
    def test_virtual_variations(self):
        with patch("socket.create_connection",side_effect=AssertionError("network not allowed")):
            rows=virtual_vehicle.run_all()+virtual_sources.run_all()
        self.assertEqual(len(rows),5)
        self.assertTrue(all(r["passed"] and r["kind"]=="simulation" and not r["hardware_access"] for r in rows))

class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first=test_report.build()
        cls.second=test_report.build()
    def test_suite_and_deterministic_comparison(self):
        a=copy.deepcopy(self.first);b=copy.deepcopy(self.second)
        self.assertEqual((a["passed"],a["total"]),(950,950))
        self.assertEqual(a["scenarios"],b["scenarios"])
        self.assertEqual(test_report.compare(a,b)["regressions"],[])
        self.assertEqual(len(a["source_sha256"]),64)
    def test_regression_detected(self):
        a=copy.deepcopy(self.first);b=copy.deepcopy(a)
        b["scenarios"][0]["passed"]=False;b["passed"]-=1
        self.assertEqual(test_report.compare(a,b)["regressions"],[a["scenarios"][0]["scenario"]])
    def test_exclusive_save_and_validation(self):
        r=copy.deepcopy(self.first)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json";test_report.save(p,r)
            self.assertEqual(test_report.load(p),r)
            with self.assertRaises(FileExistsError):test_report.save(p,r)
        r["passed"]=0
        with self.assertRaises(ValueError):test_report.validate(r)
    def test_wrong_schema_and_suite(self):
        r=copy.deepcopy(self.first);other=copy.deepcopy(r);other["suite"]="different"
        with self.assertRaises(ValueError):test_report.compare(r,other)
        with self.assertRaises(ValueError):test_report.validate({"schema":"jodiag.report.v1"})
