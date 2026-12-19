import copy
import tempfile
import unittest
from pathlib import Path
from jodiag import ev,measure_import
from jodiag.print_report import render,save_html
from jodiag.reports import build
from jodiag.dtc_info import explain,GLOSSARY

BASE=Path(__file__).resolve().parents[1]/"examples"
class EVTests(unittest.TestCase):
    def fixture(self):return ev.load(BASE/"ev-simulation.example.json")
    def test_cells_complete_and_partial(self):
        d=self.fixture();a=ev.analyze(d)["cell_snapshots"]
        self.assertTrue(a[0]["complete"])
        self.assertEqual(a[0]["delta_mv"],20)
        self.assertFalse(a[1]["complete"])
        s=ev.series(d)
        delta=next(x for x in s if x.unit=="mV")
        self.assertEqual(delta.points,((0,20),(5,None)))
    def test_cell_missing_not_zero(self):
        s=next(x for x in ev.series(self.fixture()) if x.label=="cells_v/2")
        self.assertEqual(s.points,((0,3.71),(5,None)))
    def test_unknown_count(self):
        d=self.fixture();del d["expected_cells"]
        self.assertFalse(ev.analyze(d)["cell_snapshots"][0]["complete"])
    def test_bad_values_and_time(self):
        for key,value in (("soc_user_pct",101),("pack_voltage_v",-1),("soc_real_pct",True),("time_s",-1)):
            d=self.fixture();d["samples"][0][key]=value
            with self.assertRaises(ValueError):ev.validate(d)
    def test_no_assumed_cell_count(self):
        d=self.fixture();d["samples"][0]["cells_v"]["4"]=3.7
        with self.assertRaises(ValueError):ev.validate(d)
    def test_sign_required(self):
        d=self.fixture();del d["current_sign"]
        with self.assertRaises(ValueError):ev.validate(d)
    def test_single_cell_spread_unknown(self):
        self.assertIsNone(ev.cell_stats({"cells_v":{"1":3.7}},3)["delta_mv"])

class MeasureTests(unittest.TestCase):
    def fixture(self):return measure_import.load(BASE/"jomeasure-simulation.example.json")
    def test_missing(self):
        d=self.fixture();a=measure_import.analyze(d)
        self.assertEqual(a["channels"]["Current"]["missing"],1)
        self.assertEqual(a["kind"],"simulation")
        self.assertEqual(measure_import.series(d)[1].points[1],(1,None))
    def test_calibration(self):
        d=self.fixture();d["calibration_status"]="documented_by_source"
        with self.assertRaises(ValueError):measure_import.validate(d)
    def test_unknown_units_or_channels(self):
        d=self.fixture();d["channels"]["Current"]="unknown"
        with self.assertRaises(ValueError):measure_import.validate(d)
        d=self.fixture();d["samples"][0]["Other"]=1
        with self.assertRaises(ValueError):measure_import.validate(d)
    def test_invalid_time(self):
        d=self.fixture();d["samples"][-1]["time_s"]=0
        with self.assertRaises(ValueError):measure_import.validate(d)

class PrintTests(unittest.TestCase):
    def fixture(self):
        v={"id":"demo","name":"Demo <script>","kind":"car","confidence":"unconfirmed"}
        return build(v,[{"command":"03","records":[{"ecu":"7E8","status":"ok","codes":["P0118"]}]}],"can_import")
    def test_print_escape(self):
        h=render(self.fixture())
        self.assertIn("Demo &lt;script&gt;",h)
        self.assertNotIn("<script>",h)
        self.assertIn("P0118",h)
        self.assertIn("@page",h)
    def test_exclusive_save(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.html";save_html(p,self.fixture())
            with self.assertRaises(FileExistsError):save_html(p,self.fixture())
    def test_glossary(self):
        self.assertEqual(len(GLOSSARY),24)
        self.assertTrue(explain("P0563")["known"])
        self.assertFalse(explain("P1999")["known"])
