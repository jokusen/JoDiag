import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from jodiag import adaptive_study as a, schedule_study as s, kwp_long_logger as l


class AdaptiveStudyTests(unittest.TestCase):
    def test_planner_dwell_and_fallback(self):
        p=a.Planner()
        for cmd,value in ((a.SPEED,0),(a.RPM,800),(a.TEMP,40)):
            p.observe(cmd,value,11)
        self.assertEqual(p.update(11),"baseline")
        self.assertEqual(p.update(12),"temperature_priority")
        p.observe(a.SPEED,20,16)
        p.observe(a.RPM,1400,16)
        self.assertEqual(p.update(16),"temperature_priority")
        p.observe(a.SPEED,22,23)
        p.observe(a.RPM,1500,23)
        self.assertEqual(p.update(24),"dynamics_priority")
        p.observe(a.SPEED,22,30)
        p.observe(a.RPM,1500,30)
        self.assertEqual(p.update(35),"dynamics_priority")
        self.assertEqual(p.update(41),"baseline")  # stale context, immediate fallback
        self.assertEqual(p.dynamic_until,0)

    def test_engine_off_fallback(self):
        p=a.Planner()
        for cmd,value in ((a.SPEED,0),(a.RPM,800),(a.TEMP,40)):
            p.observe(cmd,value,12)
        self.assertEqual(p.update(12),"temperature_priority")
        p.observe(a.RPM,0,13)
        self.assertEqual(p.update(13),"baseline")
        self.assertEqual(p.dynamic_until,0)

    def test_trace_causal_and_gap(self):
        t=a.Trace([(0,{a.SPEED:0}),(10,{a.SPEED:20}),(60,{a.SPEED:40})],"synthetic")
        self.assertEqual(t.at(a.SPEED,1),0)
        self.assertIsNone(t.at(a.SPEED,9.99))
        self.assertEqual(t.at(a.SPEED,10),20)
        self.assertIsNone(t.at(a.RPM,10))

    def test_csv_explicit_units_and_missing(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"reference.csv"
            with p.open("w",encoding="utf-8",newline="") as f:
                w=csv.writer(f)
                w.writerow(["Time",*[x[0] for x in a.INPUTS.values()]])
                w.writerow(["sec",*[x[1] for x in a.INPUTS.values()]])
                for n in range(61):
                    w.writerow([f"{n//60:02d}:{n%60:02d}",n,800+n*10,50,350])
            trace=a.csv_trace(p)
            self.assertEqual(trace.kind,"external_historical_recording")
            self.assertEqual(trace.at("010B",10),35)
            self.assertIsNone(trace.at("0104",10))
            self.assertIsNone(trace.at("0111",10))
            r=a.replay(trace)
            self.assertEqual(r["channels"]["0104"]["source_values"],0)
            self.assertEqual(r["channels"]["0111"]["source_values"],0)
            self.assertEqual(r["reference_sha256"],trace.sha)
            # Do not silently interpret a different displayed unit.
            p.write_text(p.read_text(encoding="utf-8").replace("mbar","kPa"),encoding="utf-8")
            with self.assertRaises(ValueError):a.csv_trace(p)

    def test_all_profiles_no_extra_traffic(self):
        trace=a.synthetic_trace()
        for scenario in s.SCENARIOS:
            baseline=a.replay(trace,scenario,False)
            adaptive=a.replay(trace,scenario,True)
            ref=s.model("baseline",scenario)
            self.assertEqual(baseline["requests"],ref["requests"])
            self.assertEqual(baseline["voltage_checks"],ref["voltage_checks"])
            self.assertEqual(set(adaptive["requests_by_profile"]),set(s.PROFILES))
            self.assertLess(adaptive["requests"],baseline["requests"])
            self.assertGreaterEqual(adaptive["minimum_observed_pause_s"],l.PREP_PAUSE-1e-8)
            self.assertTrue(all(c["source_values"]==c["requests"]>0 for c in adaptive["channels"].values()))
            self.assertLess(adaptive["channels"][a.TEMP]["mean_interval_s"],baseline["channels"][a.TEMP]["mean_interval_s"])
            self.assertFalse(adaptive["road_qualified"])
            self.assertEqual(adaptive["vehicle_requests_sent"],0)

    def test_reweight_keeps_service_history(self):
        schedule=a.StudySchedule(s.PROFILES["baseline"],0.)
        schedule.observe(a.SPEED,1,.8)
        service=schedule.service_s
        first=dict(schedule.first_due)
        schedule.reweight("dynamics_priority")
        self.assertEqual(schedule.last,{a.SPEED:1})
        self.assertEqual(schedule.service_s,service)
        self.assertEqual(schedule.first_due,first)
        self.assertEqual(schedule.due(a.SPEED),1+schedule.period(a.SPEED))
