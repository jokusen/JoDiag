"""Offline-only checks for event windows, priorities and bounded triggering."""
import unittest
from jodiag import adaptive_study as a, event_study as e, schedule_study as s, kwp_long_logger as l

class EventStudyTests(unittest.TestCase):
    def test_windows_only_observed_values(self):
        p=e.EventPlanner()
        p.observe("010D",30,0,1)
        p.observe("010B",30,5,6)
        p.observe("010C",1000,9,10)
        p.observe("010B",50,15,16)
        self.assertEqual(len(p.events),1)
        ev=p.events[0]
        self.assertEqual(ev["trigger_s"],16)
        self.assertEqual(ev["delta"],20)
        self.assertEqual([r["available_s"] for r in ev["observations"]],[6,10,16])
        self.assertEqual(ev["end_s"],36)
        self.assertFalse(p.report(20)["events"][0]["post_window_complete"])
        p.observe("010B",None,20,21)
        p.observe("010D",40,34,35)
        p.observe("010C",1400,36,37)
        self.assertEqual([r["available_s"] for r in ev["observations"]],[6,10,16,21,35])
        self.assertIsNone(ev["observations"][-2]["value"])
        self.assertTrue(p.report(37)["events"][0]["post_window_complete"])

    def test_missing_and_stale_not_a_trigger(self):
        p=e.EventPlanner()
        p.observe("010B",30,0,1)
        p.observe("010B",90,15,16)
        p.observe("010B",None,18,19)
        p.observe("010B",20,20,21)
        self.assertEqual(p.events,[])

    def test_context_required_for_boost(self):
        p=e.EventPlanner()
        p.observe("010B",30,0,1)
        p.observe("010B",60,4,5)
        fresh={"010D":(4,20),"010C":(4,1200),"0105":(4,70)}
        self.assertEqual(p.priority(5,"baseline",fresh)[0],"event_pressure_change")
        self.assertEqual(p.priority(5,"baseline",{})[0],"baseline")
        self.assertEqual(p.priority(15,"baseline",fresh)[0],"baseline")
        fresh["010C"]=(5,0)
        self.assertEqual(p.priority(5,"baseline",fresh)[0],"baseline")
        self.assertEqual(p.priority(25,"baseline",fresh)[0],"baseline")

    def test_event_storm_and_cooldown(self):
        p=e.EventPlanner()
        for t in range(120):
            p.observe("010B",30 if t%2 else 65,t,t+.1)
        starts=[x["trigger_s"] for x in p.events]
        self.assertGreater(len(starts),1)
        self.assertTrue(all(b-a>=e.POST_S+e.COOLDOWN_S-1e-8 for a,b in zip(starts,starts[1:])))
        self.assertGreater(p.suppressed,100)
        self.assertTrue(all(len(x["observations"])<=31 for x in p.events))

    def test_overdue_channel_preference(self):
        p=e.EventPlanner()
        schedule=a.StudySchedule(s.PROFILES["baseline"],0.)
        choice=schedule.next(0)
        self.assertEqual(p.choose(schedule,0,choice),choice)
        for k in schedule.active:schedule.last[k]=24.
        schedule.last["0105"]=0.
        chosen=p.choose(schedule,31.,("010D",30.))
        self.assertEqual(chosen[0],"0105")
        self.assertEqual(p.age_preferences,1)

    def test_replay_integrated(self):
        trace=e.synthetic_trace()
        for scenario in s.SCENARIOS:
            before=a.replay(trace,scenario)
            r=a.replay(trace,scenario,events=True)
            events=r["event_review"]["events"]
            self.assertEqual(len(events),5)
            self.assertEqual({x["kind"] for x in events},{"pressure_change","temperature_change"})
            self.assertTrue(all(x["post_window_complete"] for x in events))
            self.assertGreater(r["event_review"]["suppressed_triggers"],0)
            self.assertGreaterEqual(r["minimum_observed_pause_s"],l.PREP_PAUSE-1e-8)
            self.assertLessEqual(r["requests"],before["requests"])
            self.assertEqual(r["voltage_checks"],before["voltage_checks"])
            self.assertLess(r["channels"]["010B"]["mean_interval_s"],before["channels"]["010B"]["mean_interval_s"])
            self.assertTrue(all(c["requests"]>0 for c in r["channels"].values()))
            self.assertTrue(all(c["max_interval_s"]<=max(e.AGE_PREFERENCE_S.values())+2 for c in r["channels"].values()))
            self.assertFalse(r["road_qualified"])
            self.assertEqual(r["vehicle_requests_sent"],0)
            for ev in events:
                self.assertTrue(all(ev["start_s"]-1e-8<=row["available_s"]<=ev["end_s"] for row in ev["observations"]))

    def test_replay_with_missing_source(self):
        t=a.Trace([(n,{"010D":10,"010C":1000,"0105":70}) for n in range(61)],"synthetic")
        r=a.replay(t,events=True)
        self.assertEqual(r["event_review"]["events"],[])
        self.assertEqual(r["channels"]["010B"]["source_values"],0)
        self.assertGreater(r["channels"]["010B"]["missing_source_values"],0)
        with self.assertRaises(ValueError):a.replay(t,adaptive=False,events=True)
