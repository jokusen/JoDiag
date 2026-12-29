import unittest
from jodiag import schedule_study as s, kwp_long_logger as l

class ScheduleStudyTests(unittest.TestCase):
    def test_models(self):
        r=s.compare()
        self.assertEqual(len(r),6)
        for a in r:
            self.assertEqual(a["kind"],"simulation")
            self.assertFalse(a["road_qualified"])
            self.assertEqual(a["vehicle_requests_sent"],0)
            self.assertGreaterEqual(a["minimum_observed_pause_s"],l.PREP_PAUSE-1e-8)
            self.assertTrue(all(v["samples"]>0 for v in a["channels"].values()))
            self.assertGreater(a["voltage_checks"],70)
        for scenario in s.SCENARIOS:
            base,dynamics,temp=[a for a in r if a["scenario"]==scenario]
            for pid in ("010D","010C"):
                self.assertLess(dynamics["channels"][pid]["mean_interval_s"],base["channels"][pid]["mean_interval_s"])
            self.assertLess(temp["channels"]["0105"]["mean_interval_s"],base["channels"]["0105"]["mean_interval_s"])
            self.assertGreater(dynamics["channels"]["0105"]["mean_interval_s"],base["channels"]["0105"]["mean_interval_s"])

    def test_invalid_inputs(self):
        for args in (("bad","nominal",900),("baseline","bad",900),("baseline","nominal",14401)):
            with self.assertRaises(ValueError):s.model(*args)
