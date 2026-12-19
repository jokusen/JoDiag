import unittest
from unittest.mock import patch
from jodiag.combined_lab import run_all
from jodiag.virtual_vehicle import MODELS
from jodiag.interfaces import profiles

class CombinedLabTests(unittest.TestCase):
    def test_all_combinations(self):
        with patch("socket.create_connection",side_effect=AssertionError("network forbidden")):
            rows=run_all()
        self.assertEqual(len(rows),9)
        self.assertEqual(len({r["scenario"] for r in rows}),9)
        self.assertTrue(all(r["passed"] and r["kind"]=="simulation" and not r["hardware_access"] for r in rows))

    def test_faults_preserved(self):
        rows=run_all()
        for r in rows:
            kinds=[f["kind"] for f in r["findings"]["observations"]]
            if "link_loss" in r["scenario"]:
                self.assertEqual(r["actual"],"OSError")
                self.assertIn("missing",kinds)
            elif "sensor_jump" in r["scenario"]:
                self.assertIn("step_above_configured_limit",kinds)
            else:
                self.assertEqual(kinds,[])

    def test_adapter_evidence_is_not_vehicle_qualification(self):
        p=next(x for x in profiles() if x["id"]=="elm_probe")
        self.assertEqual(p["state"],"physical_adapter_probe_verified")
        self.assertFalse(p["live_connection"])
        self.assertFalse(p["write_supported"])
