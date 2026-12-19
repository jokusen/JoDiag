import unittest
from jodiag.inspection_plan import build
from jodiag.kwp_lab import frame
from jodiag.obd_replay import decode

class PlanTests(unittest.TestCase):
    def test_only_advertised_supported_and_observed(self):
        rows=[{"command":"0100","records":[{"ecu":"7A","status":"ok","supported":["03","05","14","15","10"]},{"ecu":"6E","status":"ok","supported":["05"]}]},
              {"command":"0114","records":decode("0114",frame("41 14 50 80",ecu=0x7a))}]
        r=build(rows)
        engine=r["ecus"][1];gear=r["ecus"][0]
        self.assertEqual(engine["readable_not_observed"],["0103","0105","0115"])
        self.assertEqual(gear["readable_not_observed"],["0105"])
        air=next(t for t in engine["topics"] if t["topic"]=="air_path")
        self.assertEqual(air["decoder_or_live_path_missing"],["0110"])
        self.assertFalse(r["automatic_execution"])
        self.assertEqual(r["vehicle_requests_sent"],0)
    def test_missing_discovery_not_invented(self):
        r=build([{"command":"03","records":[{"ecu":"7A","status":"ok","codes":[]}]}])
        self.assertEqual(r["ecus"],[])
