import copy
import unittest
from jodiag import adaptive_study as a, event_study as e, event_review as r

def example():
    p=e.EventPlanner()
    for pid,value,t in [
        ("010B",30,10),("010D",20,11),("010C",1000,12),
        ("010D",22,13),("010C",1450,14),("010B",50,15),
        ("010D",35,16),("010C",1450,17),("010B",52,18),
        ("010D",36,19),("010C",1500,20),("0105",None,21),
        ("010B",51,22)]:
        p.observe(pid,value,t-.1,t)
    return p.report(36)["events"][0]

class EventReviewTests(unittest.TestCase):
    def test_descriptive_comparison_and_temporal_overlap(self):
        q=r.review_event(example())
        channels={x["pid"]:x for x in q["channels"]}
        self.assertEqual(channels["010D"]["median_delta"],14.5)
        self.assertEqual(channels["010D"]["shift"],"increase")
        self.assertEqual(channels["010B"]["comparison"],"insufficient_context")
        self.assertIsNone(channels["010B"]["median_delta"])
        self.assertEqual(q["trigger_observation_bracket_s"],[10,15])
        self.assertEqual([x["pid"] for x in q["associations"]],["010D","010C"])
        self.assertTrue(all(not x["causal_relation_verified"] for x in q["associations"]))
        self.assertFalse(q["fault_cause_verified"])
        self.assertEqual([x["id"] for x in q["inspection_references"]],["air_path","throttle"])

    def test_missing_and_truncated_context(self):
        event=example()
        event["post_window_complete"]=False
        q=r.review_event(event)
        self.assertTrue(all(x["median_delta"] is None for x in q["channels"]))
        self.assertEqual(len(q["context_channels_insufficient"]),6)
        self.assertEqual(next(x for x in q["channels"] if x["pid"]=="0105")["post"]["missing"],1)

    def test_missing_breaks_step_comparison(self):
        rows=[{"available_s":1,"value":10},{"available_s":2,"value":None},
              {"available_s":3,"value":50}]
        self.assertEqual(r._steps(rows,5),[])
        rows=[{"available_s":1,"value":10},{"available_s":17,"value":50}]
        self.assertEqual(r._steps(rows,5),[])

    def test_invalid_trigger_or_timing(self):
        for key,value in (("previous_available_s",11),("delta",99),
                          ("post_window_complete",1),("trigger_value",55)):
            event=example();event[key]=value
            with self.assertRaises(ValueError):r.review_event(event)
        event=example();event["observations"][1]["available_s"]=9
        with self.assertRaises(ValueError):r.review_event(event)

    def test_no_intersection_no_association(self):
        event=example()
        for row in event["observations"]:
            if row["pid"]=="010C":row["value"]=1000
        self.assertNotIn("010C",[x["pid"] for x in r.review_event(event)["associations"]])

    def test_integrated_both_scenarios(self):
        for scenario in a.study.SCENARIOS:
            report=a.replay(e.synthetic_trace(),scenario,events=True)
            before=copy.deepcopy(report)
            q=r.review(report)
            self.assertEqual(report,before)
            self.assertEqual(q["event_count"],5)
            self.assertEqual(q["events_with_insufficient_context"],5)
            self.assertEqual(q["events_with_overlapping_observations"],1)
            self.assertEqual(q["causal_conclusions"],0)
            self.assertFalse(q["road_qualified"])
            self.assertTrue(all(not x["fault_cause_verified"] for x in q["events"]))
        report["kind"]="recorded"
        with self.assertRaises(ValueError):r.review(report)
