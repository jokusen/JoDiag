import unittest
from jodiag.telemetry import lpg_series,obd_series,segments
from jodiag.interfaces import profiles
class TelemetryTests(unittest.TestCase):
    def test_lpg_rejects_negative_start_and_backward_time(self):
        for times in ((-0.25,), (0, 2, 1.5), (3, 3, 0)):
            with self.subTest(times=times):
                with self.assertRaisesRegex(ValueError, "Invalid LPG time"):
                    lpg_series([{"time_s": t, "rpm": 800} for t in times])

    def test_lpg_checks_time_even_across_missing_samples(self):
        with self.assertRaisesRegex(ValueError, "Invalid LPG time"):
            lpg_series([{"time_s": 0, "rpm": 800}, {"time_s": 2},
                        {"time_s": 1, "rpm": 900}])

    def test_lpg_equal_times_preserve_order_and_gaps(self):
        series, = lpg_series([{"time_s": 0, "rpm": 800},
                              {"time_s": 0, "rpm": 810},
                              {"time_s": 1.5},
                              {"time_s": 1.5, "rpm": 900}])
        self.assertEqual(series.points, ((0, 800), (0, 810), (1.5, None), (1.5, 900)))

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
    def test_obd_rejects_nonfinite_fields(self):
        def sample(value=0.45, elapsed_s=1.5, sensor_trim_pct=-2.5):
            row = {"ecu": "7E8", "status": "ok", "label": "O2", "unit": "V",
                   "value": value, "sensor_trim_pct": sensor_trim_pct}
            return {"command": "0114", "elapsed_s": elapsed_s, "records": [row]}

        expected = {"V": ((1.5, 0.45),), "%": ((1.5, -2.5),)}
        self.assertEqual({s.unit: s.points for s in obd_series([sample()])}, expected)
        for field, error in (("value", "Invalid sample"),
                             ("elapsed_s", "Invalid or incomplete elapsed time"),
                             ("sensor_trim_pct", "Invalid sensor trim")):
            for bad in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, bad=bad):
                    with self.assertRaisesRegex(ValueError, "^" + error + "$"):
                        obd_series([sample(**{field: bad})])

    def test_registry(self):
        p=profiles()
        self.assertEqual(len({x["id"] for x in p}),len(p))
        self.assertTrue(all(not x["live_connection"] and not x["write_supported"] for x in p))
