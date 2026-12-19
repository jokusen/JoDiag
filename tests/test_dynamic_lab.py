import copy
import unittest
from unittest.mock import patch
from jodiag import dynamic_lab as d

class DynamicLabTests(unittest.TestCase):
    def test_scenarios(self):
        with patch("socket.create_connection",side_effect=AssertionError("No network")):
            rows=d.run_all()
        self.assertEqual(len(rows),15)
        self.assertTrue(all(r["passed"] and r["kind"]=="simulation" and not r["hardware_access"] and r["vehicle_requests_sent"]==0 for r in rows))
        self.assertEqual(rows,d.run_all())
    def test_independent_analysis(self):
        data=d.make("motor_normal")
        for r in data["samples"][4:8]:r["trim"]=22
        findings=d.analyze(data)["findings"]
        self.assertEqual([x["code"] for x in findings],["idle_trim_pattern"])
        self.assertTrue(findings[0]["hypothesis_only"])
        self.assertFalse(findings[0]["component_fault_verified"])
    def test_no_missing_as_zero(self):
        r=d.run("rdks_no_reception")
        p=next(s["points"] for s in r["series"] if s["label"]=="pressure")
        self.assertTrue(all(v is None for _,v in p[7:]))
        self.assertEqual(r["actual"],["reception_gap"])
        self.assertEqual(d.run("ev_missing_cells")["actual"],["insufficient_evidence"])
    def test_temperature_and_pressure(self):
        self.assertEqual(d.run("rdks_temperature_change")["actual"],[])
        data=d.make("rdks_pressure_loss")
        for i,r in enumerate(data["samples"]):r["temperature"]=20-i
        self.assertNotIn("pressure_drop_pattern",[x["code"] for x in d.analyze(data)["findings"]])
    def test_reject_bad_inputs(self):
        data=d.make("motor_normal")
        for key,value in (("kind","recorded"),("clock","unsynchronized"),("domain","ev")):
            with self.assertRaises(ValueError):d.analyze({**data,key:value})
        for key,value in (("time_s",1),("trim",float("nan")),("closed_loop",True)):
            bad=copy.deepcopy(data);bad["samples"][0][key]=value
            with self.assertRaises(ValueError):d.analyze(bad)
    def test_wrong_speed_conditions(self):
        data=d.make("motor_idle_trim")
        for r in data["samples"][8:]:r["rpm"]=800
        self.assertEqual([x["code"] for x in d.analyze(data)["findings"]],["insufficient_evidence"])
