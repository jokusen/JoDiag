import copy
import unittest
from unittest.mock import patch
from jodiag import virtual_scan,scan_lab,scan_plan

class VirtualScanTests(unittest.TestCase):
    def test_all_scenarios_no_hardware(self):
        with patch("jodiag.auto_vehicle.open_serial",side_effect=AssertionError("No serial hardware")), patch("socket.create_connection",side_effect=AssertionError("No network")):
            rows=scan_lab.run_all()
        self.assertEqual(len(rows),11)
        self.assertTrue(all(r["passed"] for r in rows),rows)
    def test_full_workflow(self):
        for model,count in (("clio_sim",5),("zoe_sim",15)):
            r=virtual_scan.run(model)
            self.assertEqual(r["reviewed_ecus"],count)
            self.assertEqual(r["sessions_opened"],r["sessions_closed"])
            self.assertEqual(r["identity"]["status"],"synthetic_vin_read")
            for row in r["ecu_results"]:
                self.assertIsNotNone(row["measurement"])
                self.assertIsNotNone(row["faults"])
                self.assertFalse(row["faults"]["fault_memory_complete_verified"])
            self.assertFalse(r["live_scan_authorized"])
    def test_explicit_cancellation(self):
        r=virtual_scan.run("zoe_sim",cancelled=lambda:True)
        self.assertEqual(r["status"],"cancelled")
        self.assertEqual(r["sessions_opened"],[])
        self.assertIsNone(r["identity"]["vin"])
    def test_conflict_stop(self):
        r=virtual_scan.run("zoe_sim","vin_conflict")
        self.assertEqual(r["sessions_opened"],[0,1])
        self.assertIsNone(r["identity"]["vin"])
        self.assertEqual(r["unattempted_ecus"],13)
    def test_measurement_invalid(self):
        r=virtual_scan.run("zoe_sim","truncated")
        self.assertEqual(r["ecu_results"][1]["state"],"invalid_response")
        self.assertIsNone(r["ecu_results"][1]["measurement"])

class ScanPlanTests(unittest.TestCase):
    def comparison(self):
        return {"schema":"jodiag.ecu_comparison.v1","scope":"synthetic","observation_kind":"simulation",
                "live_scan_authorized":False,"vehicle_requests_sent":0,"rows":[
                    {"transport":"can","request":"745","response":"765","status":"named_candidate","names":["Synthetic"],"observed_count":2},
                    {"transport":"can","request":"712","response":"732","status":"unmapped","names":[],"observed_count":1}]}
    def test_plan_not_executable(self):
        r=scan_plan.build(self.comparison())
        self.assertEqual(r["counts"],{"identity_review_required":1,"source_review_required":1})
        self.assertFalse(r["live_scan_authorized"])
        self.assertTrue(all(not row["automatic_execution"] for row in r["candidates"]))
    def test_plan_rejects_bad_inputs(self):
        for changes in ({"live_scan_authorized":True},{"vehicle_requests_sent":1},{"scope":""}):
            with self.assertRaises(ValueError):scan_plan.build({**self.comparison(),**changes})
        r=self.comparison();r["rows"].append(copy.deepcopy(r["rows"][0]))
        with self.assertRaises(ValueError):scan_plan.build(r)
        r=self.comparison();r["rows"][0]["response"]="FFFFFFFF"
        with self.assertRaises(ValueError):scan_plan.build(r)
