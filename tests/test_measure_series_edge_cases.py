import unittest
from jodiag.measure_import import series


class SeriesEdgeCaseTests(unittest.TestCase):
    def test_duplicate_times_and_missing_channels(self):
        data = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "synthetic",
            "calibration_status": "not_applicable",
            "channels": {"voltage": "mV", "current": "A", "temperature": "°C"},
            "samples": [
                {"time_s": 0, "current": 0, "voltage": 3},
                {"time_s": 0, "voltage": None, "current": -2},
                {"time_s": 0, "voltage": 0, "temperature": None},
                {"time_s": 1.5, "current": None},
                {"time_s": 1.5, "current": 4, "voltage": -1},
                {"time_s": 2},
            ],
        }
        result = series(data)
        self.assertEqual([s.label for s in result], ["voltage", "current", "temperature"])
        self.assertEqual([s.unit for s in result], ["mV", "A", "°C"])
        self.assertEqual([s.axis for s in result], ["Zeit [s]", "Zeit [s]", "Zeit [s]"])
        self.assertEqual(result[0].points, (
            (0, 3), (0, None), (0, 0), (1.5, None), (1.5, -1), (2, None),
        ))
        self.assertEqual(result[1].points, (
            (0, 0), (0, -2), (0, None), (1.5, None), (1.5, 4), (2, None),
        ))
        self.assertEqual(result[2].points, (
            (0, None), (0, None), (0, None), (1.5, None), (1.5, None), (2, None),
        ))

    def test_extreme_finite_values_and_zero(self):
        data = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "synthetic",
            "calibration_status": "not_applicable",
            "channels": {"power": "W", "gain": "dB"},
            "samples": [
                {"time_s": 0, "power": 1e308, "gain": -1e-300},
                {"time_s": 1e-300, "power": -1e308, "gain": 1e-300},
                {"time_s": 1e-300, "power": 0, "gain": 0.0},
                {"time_s": 1e300, "power": 9007199254740993, "gain": None},
            ],
        }
        result = series(data)
        self.assertEqual([s.label for s in result], ["power", "gain"])
        self.assertEqual([s.unit for s in result], ["W", "dB"])
        self.assertEqual([s.axis for s in result], ["Zeit [s]", "Zeit [s]"])
        self.assertEqual(result[0].points, (
            (0, 1e308), (1e-300, -1e308), (1e-300, 0), (1e300, 9007199254740993),
        ))
        self.assertEqual(result[1].points, (
            (0, -1e-300), (1e-300, 1e-300), (1e-300, 0.0), (1e300, None),
        ))

    def test_reject_nonfinite_times_and_values(self):
        base = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "synthetic",
            "calibration_status": "not_applicable",
            "channels": {"voltage": "V", "current": "mA"},
            "samples": [{"time_s": 0, "voltage": 0, "current": None}],
        }
        for value in (float('nan'), float('inf'), -float('inf')):
            with self.subTest(field="time_s", value=value):
                row = dict(base["samples"][0], time_s=value)
                with self.assertRaises(ValueError):
                    series(dict(base, samples=[row]))
            with self.subTest(field="current", value=value):
                row = dict(base["samples"][0], current=value)
                with self.assertRaises(ValueError):
                    series(dict(base, samples=[row]))
