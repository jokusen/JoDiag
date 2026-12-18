import unittest
from jodiag.telemetry import lpg_series,obd_series,segments
from jodiag.interfaces import profiles
class TelemetryTests(unittest.TestCase):
    def test_missing(self):
        s=lpg_series([{"time_s":0,"rpm":800},{"time_s":1},{"time_s":2,"rpm":900}])[0]
        self.assertEqual(s.points,((0,800),(1,None),(2,900)))
        self.assertEqual(len(segments(s)),2)
    def test_pressure_distinction(self):
        s=lpg_series([{"time_s":0,"gas_pressure_absolute_kpa":200,"gas_pressure_differential_kpa":100}])
        self.assertEqual({x.unit for x in s},{"kPa absolute","kPa differential"})
    def test_obd_index(self):
        tx=[{"command":"010C","records":[{"ecu":"7E8","status":"ok","label":"rpm","unit":"rpm","value":800},{"ecu":"7E9","status":"ok","label":"rpm","unit":"rpm","value":810}]},
            {"command":"010C","records":[{"ecu":"7E8","status":"negative_response"}]}]
        s=obd_series(tx)
        self.assertEqual(len(s),2)
        self.assertTrue(all(x.axis=="Abfrageindex" and len(x.points)==2 for x in s))
        self.assertTrue(all(x.points[-1]==(1,None) for x in s))
    def test_registry(self):
        p=profiles()
        self.assertEqual(len({x["id"] for x in p}),len(p))
        self.assertTrue(all(not x["live_connection"] and not x["write_supported"] for x in p))
