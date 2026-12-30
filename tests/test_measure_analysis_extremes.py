import unittest
from jodiag.measure_import import analyze


class AnalysisExtremesTests(unittest.TestCase):
    def test_channel_extremes_and_provenance(self):
        base = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "synthetic extremes",
            "calibration_status": "not_applicable",
            "channels": {
                "absent": "V", "constant": "mA", "negative": "°C",
                "large": "Ohm", "small": "s",
            },
            "samples": [
                {"time_s": 0, "absent": None, "constant": 7.5, "negative": -4,
                 "large": 1e300, "small": 3e-300},
                {"time_s": 1, "constant": 7.5, "negative": -12.5,
                 "large": 3e300, "small": None},
                {"time_s": 2, "absent": None, "constant": 7.5,
                 "large": None, "small": 1e-300},
                {"time_s": 3, "constant": 7.5, "negative": -1.5,
                 "large": 2e300},
            ],
        }
        expected = [
            ("absent", "V", 0, 4, None, None),
            ("constant", "mA", 4, 0, 7.5, 7.5),
            ("negative", "°C", 3, 1, -12.5, -1.5),
            ("large", "Ohm", 3, 1, 1e300, 3e300),
            ("small", "s", 2, 2, 1e-300, 3e-300),
        ]
        for kind, source, status in [
            ("simulation", "synthetic extremes", "not_applicable"),
            ("recorded", "synthetic recording A", "unverified"),
            ("recorded", "synthetic recording B", "documented_by_source"),
        ]:
            with self.subTest(kind=kind, status=status):
                data = dict(base, kind=kind, source=source, calibration_status=status)
                result = analyze(data)
                self.assertEqual(result["kind"], kind)
                self.assertEqual(result["source"], source)
                self.assertEqual(result["calibration_status"], status)
                for name, unit, observed, missing, minimum, maximum in expected:
                    with self.subTest(channel=name):
                        channel = result["channels"][name]
                        self.assertEqual(channel["unit"], unit)
                        self.assertEqual(channel["observed"], observed)
                        self.assertEqual(channel["missing"], missing)
                        self.assertEqual(channel["min"], minimum)
                        self.assertEqual(channel["max"], maximum)

    def test_rejects_nonfinite_measurements(self):
        base = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "synthetic nonfinite values",
            "calibration_status": "not_applicable",
            "channels": {"voltage": "V"},
        }
        for value in [float('nan'), float('inf'), -float('inf')]:
            with self.subTest(value=value):
                data = dict(base, samples=[{"time_s": 0, "voltage": value}])
                with self.assertRaises(ValueError):
                    analyze(data)
