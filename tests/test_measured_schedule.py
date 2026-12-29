"""Measured-timing study contract with synthetic timing fixtures."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from jodiag import measured_schedule as m,kwp_long_logger as l,schedule_study as s

class MeasuredScheduleTests(unittest.TestCase):
    def fixture(self):
        rows=[];events=[]
        now=0.
        for n in range(6):
            for pid in l.profile_periods(l.PREP_PROFILE):
                rows.append({"command":pid,"elapsed_s":now,"response_elapsed_s":now+.219,"status":"ok"})
                now+=.766
            events.append({"event":"voltage_check","started_elapsed_s":now,
                           "elapsed_s":now+.109,"accepted":True})
            now+=.656
        return rows,events

    def test_timing_and_profile_comparison(self):
        rows,events=self.fixture()
        t=m.timing(rows,events)
        self.assertEqual(t["minimum_observed_gap_s"],.547)
        self.assertEqual(set(t["reply_median_s"].values()),{.219})
        for scenario in ("median","slower"):
            base=m.model(s.PROFILES["baseline"],t,1200,scenario)
            balanced=m.model(m.BALANCED,t,1200,scenario)
            self.assertGreaterEqual(balanced["pause_proxy_s"],l.PREP_PAUSE)
            self.assertLess(balanced["channels"]["010D"]["mean_interval_s"],
                            base["channels"]["010D"]["mean_interval_s"])
            self.assertGreater(balanced["channels"]["0105"]["mean_interval_s"],
                               base["channels"]["0105"]["mean_interval_s"])
            self.assertTrue(all(v["samples"]>0 for v in balanced["channels"].values()))
            self.assertGreater(balanced["voltage_checks"],100)
            self.assertEqual(balanced,m.model(m.BALANCED,t,1200,scenario))

    def test_invalid_or_insufficient_evidence(self):
        rows,events=self.fixture()
        with self.assertRaises(ValueError):m.timing(rows,[])
        with self.assertRaises(ValueError):m.timing(rows[:6],events)
        events[0]["accepted"]=False
        with self.assertRaises(ValueError):m.timing(rows,events)
        events[0]["accepted"]=True
        rows[1]["elapsed_s"]=rows[0]["response_elapsed_s"]+.1
        with self.assertRaises(ValueError):m.timing(rows,events)

    def test_no_simulation_as_recorded_evidence(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"demo"
            l.demo(p,"7A",60,profile=l.PREP_PROFILE)
            with self.assertRaises(ValueError):m.review(p)
