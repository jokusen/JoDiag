import copy
import unittest
from unittest.mock import patch
from jodiag import hypothesis_lab as h,dynamic_lab as d

class HypothesisLabTests(unittest.TestCase):
    def test_quality_scenarios(self):
        with patch("socket.create_connection",side_effect=AssertionError("No network")):
            rows=h.run_all()
        self.assertEqual(len(rows),12)
        self.assertTrue(all(r["passed"] and r["kind"]=="simulation" and not r["hardware_access"] for r in rows))
    def test_missing_and_duplicate_evidence(self):
        a=h.evidence("trim_profile","idle_high","synthetic")
        b=h.evidence("intake_integrity","unknown","missing")
        x=h.review("motor_trim",[a]);y=h.review("motor_trim",[a,a,b])
        self.assertEqual(x["hypotheses"],y["hypotheses"])
        self.assertEqual(x["remaining_count"],4)
        self.assertTrue(any(t["previously_unknown"] for t in y["next_tests"]))
    def test_conflict_blocks_ranking(self):
        r=h.review("rdks",[h.evidence("pressure_reference",o,"synthetic") for o in ("stable","drop_confirmed")])
        self.assertEqual(r["status"],"conflicting_evidence")
        self.assertEqual(r["next_tests"],[])
    def test_other_is_never_eliminated(self):
        for model in h.MODELS:
            r=h.review(model)
            self.assertTrue(r["next_tests"])
            m=h.MODELS[model]
            observations=[h.evidence(k,v[2][0],"synthetic") for k,v in m["tests"].items()]
            r=h.review(model,observations)
            other=next(x for x in r["hypotheses"] if x["id"]=="other")
            self.assertEqual(other["state"],"unresolved")
            self.assertFalse(r["repair_verified"])
    def test_dynamic_data_not_scenario_label(self):
        data=d.make("motor_normal")
        for r in data["samples"][4:8]:r["trim"]=22
        result=h.from_dynamic(data)
        self.assertEqual(result["observations"][0]["outcome"],"idle_high")
        self.assertEqual(result["remaining_count"],4)
    def test_repeat_strict_conditions(self):
        a=d.make("motor_idle_trim");b=d.make("motor_normal")
        self.assertEqual(h.repeat("motor_trim",a,b)["status"],"not_comparable")
        c=copy.deepcopy(a);c["scenario"]="motor_normal"
        self.assertEqual(h.repeat("motor_trim",a,c,conditions_confirmed=True)["status"],"not_comparable")
        c=copy.deepcopy(b);c["samples"][6]["rpm"]=900
        self.assertEqual(h.repeat("motor_trim",a,c,conditions_confirmed=True)["status"],"not_comparable")
        r=h.repeat("motor_trim",a,b,conditions_confirmed=True)
        self.assertEqual(r["status"],"pattern_not_observed_in_repeat")
        self.assertFalse(r["repair_verified"])
    def test_reject_real_evidence(self):
        with self.assertRaises(ValueError):h.review("rdks",[{**h.evidence("rf_observation","gap","test"),"kind":"recorded"}])
        with self.assertRaises(ValueError):h.from_dynamic(d.make("ev_normal"),model="motor_trim")
