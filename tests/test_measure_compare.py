import copy
import unittest
from jodiag.measure_compare import prepare
from jodiag.knowledge import catalog,relevant

class CompareTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{"command":"010C","elapsed_s":t,"records":[{"ecu":"7A","status":"ok","label":"RPM","unit":"rpm","value":800}]} for t in (2,4,6)]
        self.measure={"schema":"jodiag.measure.v1","source":"synthetic example","kind":"simulation","calibration_status":"not_applicable",
                      "channels":{"voltage":"V"},"samples":[{"time_s":0,"voltage":.4},{"time_s":2,"voltage":None},{"time_s":4,"voltage":.8}]}
        self.opts={"obd_kind":"simulation","obd_anchor_s":4,"measure_anchor_s":2,"anchor_note":"synthetic event","confirmed":True}
    def test_alignment_retains_samples_and_provenance(self):
        a,b=copy.deepcopy(self.rows),copy.deepcopy(self.measure)
        s,m=prepare(self.rows,self.measure,**self.opts)
        self.assertEqual(s[1].points,((2,.4),(4,None),(6,.8)))
        self.assertEqual(m["overlap_s"],[2,6])
        self.assertFalse(m["synchronization_verified"])
        self.assertEqual(m["kind"],"simulation")
        self.assertEqual(self.rows,a);self.assertEqual(self.measure,b)
    def test_reject_bad_inputs(self):
        for opts in ({"obd_kind":"recorded"},{"obd_anchor_s":20},{"confirmed":False},{"anchor_note":""},{"measure_anchor_s":float("nan")}):
            with self.assertRaises(ValueError):prepare(self.rows,self.measure,**(self.opts|opts))
        with self.assertRaises(ValueError):prepare([{k:v for k,v in r.items() if k!="elapsed_s"} for r in self.rows],self.measure,**self.opts)
    def test_full_catalog_unique(self):
        cards=catalog()
        self.assertEqual(len({c["id"] for c in cards}),13)
        self.assertTrue(all(c["sources"] and c["conditions"] and c["checks"] for c in cards))
        self.assertIn("abs",{c["id"] for c in cards})
        self.assertNotIn("abs",{c["id"] for c in relevant(self.rows)})
