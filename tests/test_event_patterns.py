import copy
import math
import unittest
from unittest.mock import patch
from jodiag import adaptive_study as a,event_study as e,event_patterns as p


class EventPatternTests(unittest.TestCase):
    def test_duplicates_and_recurrence(self):
        first=e.synthetic_trace(900)
        second=e.synthetic_trace(1080)
        duplicate=a.Trace(copy.deepcopy(first.frames),first.kind)
        duplicate.sha="a"*64
        for scenario in a.study.SCENARIOS:
            q=p.study([first,second,duplicate],scenario)
            self.assertEqual(q["distinct_traces"],2)
            self.assertEqual(q["duplicate_traces_skipped"],1)
            self.assertEqual(q["observations"],11)
            self.assertEqual(q["cross_trace_patterns"],3)
            self.assertEqual(sum(x["occurrences"] for x in q["patterns"]),11)
            self.assertFalse(q["independent_journeys_verified"])
            self.assertFalse(q["fault_frequency_estimated"])
            self.assertFalse(q["condition_exposure_measured"])
            self.assertEqual(q["causal_conclusions"],0)
            for pattern in q["patterns"]:
                if pattern["status"]=="context_incomplete":
                    self.assertTrue(any(not x["context"]["context_complete"] for x in pattern["observations"]))
                if pattern["status"]=="repeated_across_distinct_traces":
                    self.assertEqual(pattern["distinct_traces"],2)
        q=p.study([first,duplicate])
        self.assertEqual(q["distinct_traces"],1)
        self.assertEqual(q["cross_trace_patterns"],0)
        self.assertEqual(q["observations"],5)
        self.assertTrue(any(x["status"]=="repeated_within_trace" for x in q["patterns"]))

    def test_offline_capacity_independent_of_builtin_float_sum(self):
        # The pressure-event periods expose the difference between sequential
        # and compensated summation (e.g. Python 3.11 versus newer Python).
        def sequential(values):
            total=0.
            for value in values:
                total+=value
            return total
        periods=e.PERIODS["pressure_change"]
        self.assertNotEqual(sequential(1/x for x in periods.values()),
                            math.fsum(1/x for x in periods.values()))
        traces=[e.synthetic_trace(900),e.synthetic_trace(1080)]
        with patch.object(a.l,"sum",sequential,create=True):
            legacy=p.study(traces,"variable_latency")
        with patch.object(a.l,"sum",math.fsum,create=True):
            compensated=p.study(traces,"variable_latency")
        self.assertEqual(legacy,compensated)
        # Reweighting, baseline and measured replay share the same offline
        # capacity calculation; the hardware logger is not changed.
        with patch.object(a.l,"sum",sequential,create=True):
            schedule=a.StudySchedule(a.study.PROFILES["baseline"],0.)
            schedule.observe(a.SPEED,1.,1.)
            schedule.reweight("event_pressure_change",periods)
            expected=max(1.,schedule.service_s*math.fsum(1/x for x in periods.values())/a.l.UTILIZATION)
            self.assertEqual(schedule.scale,expected)
            self.assertEqual(schedule.last,{a.SPEED:1.})
            # The live capacity implementation retains its original behavior.
            live=a.l.CapacitySchedule(periods,0.)
            self.assertNotEqual(live.scale,max(1.,live.service_s*math.fsum(1/x for x in periods.values())/a.l.UTILIZATION))

    def test_numeric_representation_and_metadata(self):
        first=e.synthetic_trace(60)
        second=a.Trace([(float(t),{k:float(v) for k,v in values.items()})
                         for t,values in first.frames],first.kind)
        self.assertEqual(p.fingerprint(first),p.fingerprint(second))
        second.frames[-1][1]["010B"]+=1
        self.assertNotEqual(p.fingerprint(first),p.fingerprint(second))

    def test_context_is_causal(self):
        event={"trigger_s":20,"observations":[
            {"pid":"010D","available_s":15,"value":20},
            {"pid":"010D","available_s":19,"value":30},
            {"pid":"010C","available_s":18,"value":2300},
            {"pid":"0105","available_s":17,"value":60},
            {"pid":"0105","available_s":21,"value":80},
            {"pid":"010C","available_s":22,"value":4000}]}
        q=p.context(event)
        self.assertEqual(q["movement"],"speed_rising")
        self.assertEqual(q["rpm_band_lower"],2000)
        self.assertEqual(q["temperature_band"],"below_65")
        self.assertTrue(q["context_complete"])
        event["observations"].insert(4,{"pid":"0105","available_s":19.5,"value":None})
        q=p.context(event)
        self.assertEqual(q["temperature_band"],"unknown")
        self.assertFalse(q["context_complete"])

    def test_speed_missing_and_engine_stop(self):
        ev={"trigger_s":20,"observations":[
            {"pid":"010D","available_s":11,"value":20},
            {"pid":"010D","available_s":20,"value":40},
            {"pid":"010C","available_s":19,"value":1000},
            {"pid":"0105","available_s":9,"value":70}]}
        q=p.context(ev)
        self.assertEqual(q["movement"],"unknown")
        self.assertFalse(q["context_complete"])
        ev["observations"][2]["value"]=0
        self.assertEqual(p.context(ev)["movement"],"engine_stopped")

    def test_provenance_separation_and_empty_event_list(self):
        synthetic=e.synthetic_trace(60)
        historical=a.Trace(synthetic.frames,"external_historical_recording")
        with self.assertRaises(ValueError):p.study([historical,synthetic])
        with self.assertRaises(ValueError):p.study([])
        with self.assertRaises(ValueError):p.study([synthetic],"unknown")
        empty=a.Trace([(n,{"010D":0,"010C":800,"0105":70,"010B":30})
                       for n in range(61)],"synthetic")
        q=p.study([empty])
        self.assertEqual(q["distinct_traces"],1)
        self.assertEqual(q["patterns"],[])
        self.assertEqual(q["observations"],0)
        self.assertFalse(q["fault_frequency_estimated"])
