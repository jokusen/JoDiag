import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jodiag import canze_log,canze_data,simulator
from jodiag.dtc_info import explain
from jodiag.telemetry import segments

HEAD="Datetime,SID,Name,Value,Unit\n"
class CanzeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.file=Path(self.temp.name)/"example.log"
    def read(self,s,module=canze_log):
        self.file.write_text(s,encoding="utf-8")
        return module.load(self.file)
    def test_native_fields(self):
        rows=self.read(HEAD+"20261219120000000,abc.1,SOC,40,%\n20261219120000500,abc.2,Voltage,350,V\n20261219120001000,abc.1,SOC,Nan,%\n20261219120002000,abc.1,SOC,41,%\n")
        s=canze_log.series(rows)[0]
        self.assertEqual(s.points,((0,40), (1,None),(2,41)))
        self.assertEqual(len(segments(s)),2)
        self.assertEqual(canze_log.analyze(rows)["channels"][0]["numeric_rows"],2)
    def test_no_invented_timezone_or_numeric_text(self):
        rows=self.read(HEAD+"20261219120000000,x,Text,123,\n")
        self.assertIsNone(rows[0]["value"])
        self.assertEqual(canze_log.series(rows),[])
        self.assertIn("timezone unknown",canze_log.analyze(rows)["clock"])
    def test_separate_units_and_ids(self):
        rows=self.read(HEAD+"20261219120000000,x,A,1,V\n20261219120000000,x,A,2,mV\n20261219120000000,y,A,3,V\n")
        self.assertEqual(len(canze_log.series(rows)),3)
    def test_bad_header_ambiguous_commas_clock(self):
        for text in ("Datetime,SID\n",HEAD+"20261219120000000,x,Name,with comma,1,V\n",
                     HEAD+"20261219120001000,x,A,1,V\n20261219120000000,x,A,2,V\n"):
            with self.assertRaises(ValueError):self.read(text)
    def test_data_logger(self):
        a="7000000000;2026-12-19-12-00-00;1,500;3,000;40 %;350 V;10 A;0 %;0 Nm;1;1.5;-;100\n"
        b="7000000020;2026-12-19-12-00-05;0,000;2,000;41 %;351 V;null;0 %;0 Nm;1;0;-;100\n"
        rows=self.read(a+b,canze_data)
        self.assertEqual(rows[1]["time_s"],5.12)
        self.assertEqual(rows[0]["dc_power_variable"],"3,000")
        series=canze_data.series(rows)
        self.assertEqual(next(s for s in series if s.label=="dc_current_print").points,((0,10),(5.12,None)))
        self.assertNotIn("dc_power_variable",[s.label for s in series])
    def test_data_logger_wrong_layout(self):
        with self.assertRaises(ValueError):self.read("1;2;3\n",canze_data)
    def test_data_logger_distinct_units(self):
        rows=[{"time_s":0,**dict.fromkeys(canze_data.PRINTED,"1 V")},
              {"time_s":1,**dict.fromkeys(canze_data.PRINTED,"2 mV")}]
        s=[s for s in canze_data.series(rows) if s.label=="dc_voltage_print"]
        self.assertEqual({x.unit for x in s},{"V","mV"})
        self.assertTrue(all(any(v is None for _,v in x.points) for x in s))

class SimulatorTests(unittest.TestCase):
    def test_all_scenarios_no_hardware(self):
        with patch("socket.create_connection",side_effect=AssertionError("network forbidden")):
            results=simulator.run_all()
        self.assertEqual(len(results),11)
        self.assertTrue(all(r["passed"] and r["kind"]=="simulation" and not r["hardware_access"] for r in results))
        self.assertTrue(all("04" not in r["commands"] for r in results))
    def test_cancel_and_setup_no_vehicle_requests(self):
        self.assertNotIn("03",simulator.run("cancelled")["commands"])
        self.assertNotIn("0100",simulator.run("setup_rejected")["commands"])
    def test_bad_reply_stops(self):
        self.assertEqual(simulator.run("wrong_pid")["commands"].count("010C"),1)
        self.assertNotIn("010C",simulator.run("truncated")["commands"])
    def test_multiframe_observations(self):
        r=simulator.run("multiframe")
        self.assertEqual([x["code"] for x in r["dtc_observations"][0]["codes"]],["P0133","P0300","P0562"])
    def test_new_glossary_entries(self):
        for code in ("P0101","P0204","P0299","P0340","P0401","P0700","P0755"):
            self.assertTrue(explain(code)["known"])
        self.assertFalse(explain("P1999")["known"])
