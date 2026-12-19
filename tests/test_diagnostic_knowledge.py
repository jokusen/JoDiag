import unittest
from jodiag import knowledge,obd_replay,can_replay,lambda_review
from jodiag.kwp_lab import frame
from jodiag.live import READS
from jodiag.telemetry import obd_series

class KnowledgeTests(unittest.TestCase):
    def row(self,pid,data,ecu=0x7a):
        return {"command":"01"+pid,"records":obd_replay.decode("01"+pid,frame("41 "+pid+" "+data,ecu=ecu))}
    def test_state_decoders_match(self):
        for pid,data,key in (("03","02 00","fuel_systems"),("13","03","sensor_locations")):
            kwp=self.row(pid,data)["records"][0]
            raw="41 "+pid+" "+data
            can=can_replay.decode("01"+pid,[{"id":"7E8","data":f"{len(bytes.fromhex(raw)):02X} "+raw}])[0]
            self.assertEqual(kwp[key],can[key])
            self.assertNotIn("value",kwp)
            self.assertIn("01"+pid,READS)
        self.assertEqual(self.row("13","03")["records"][0]["sensor_locations"],[{"bank":1,"sensor":1},{"bank":1,"sensor":2}])
    def test_unknown_and_malformed(self):
        self.assertEqual(self.row("03","03 00")["records"][0]["fuel_systems"][0]["state"],"reserved")
        for p,d in (("03","02"),("13","03 00")):
            with self.assertRaises(ValueError):self.row(p,d)
    def test_context_never_invents_regulation(self):
        self.assertIsNone(knowledge.context([],"7A")["closed_loop_observed"])
        self.assertIsNone(knowledge.context([self.row("03","02 00",0x6e)],"7A")["closed_loop_observed"])
        self.assertFalse(knowledge.context([self.row("03","01 00")],"7A")["closed_loop_observed"])
        self.assertTrue(knowledge.context([self.row("03","02 00")],"7A")["closed_loop_observed"])
        self.assertIsNone(knowledge.context([self.row("03","00 00")],"7A")["closed_loop_observed"])
        fault=knowledge.context([self.row("03","10 00")],"7A")
        self.assertTrue(fault["closed_loop_observed"])
        self.assertFalse(fault["normal_closed_loop_observed"])
    def test_lambda_context_no_false_verdict(self):
        rows=[self.row("03","02 00"),self.row("13","03"),self.row("14","50 80")]
        r=lambda_review.review(rows,"7A")
        self.assertTrue(r["operating_context"]["closed_loop_observed"])
        self.assertNotIn("role",r["channels"]["1"])
        self.assertEqual(r["assessment"],"descriptive_only")
        self.assertEqual(len(obd_series(rows)),2)
    def test_catalog_scope_and_copy(self):
        cards=knowledge.catalog();self.assertEqual(len(cards),13)
        self.assertTrue(all(c["sources"] and c["conditions"] and c["scope"] for c in cards))
        cards[0]["pids"].clear()
        self.assertIn("0114",knowledge.catalog()[0]["pids"])
        self.assertEqual([x["id"] for x in knowledge.relevant([self.row("05","50")])],["coolant"])
