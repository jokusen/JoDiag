import unittest

from jodiag.measure_import import analyze, series
from jodiag.telemetry import Series, layout, lpg_series, obd_series, segments


class EmptyMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "schema": "jodiag.measure.v1",
            "source": "synthetic example",
            "kind": "simulation",
            "calibration_status": "not_applicable",
            "channels": {"voltage": "V"},
            "samples": [],
        }

    def test_analysis_rejects_empty_samples(self):
        with self.assertRaisesRegex(ValueError, "Invalid measurement count"):
            analyze(self.data)

    def test_analysis_rejects_empty_channels(self):
        self.data["channels"] = {}
        self.data["samples"] = [{"time_s": 0}]
        with self.assertRaisesRegex(ValueError, "Invalid channel count"):
            analyze(self.data)

    def test_all_missing_values_have_no_extrema(self):
        self.data["samples"] = [{"time_s": 0, "voltage": None}, {"time_s": 1}]
        result = analyze(self.data)
        self.assertEqual(result["channels"]["voltage"], {
            "unit": "V", "observed": 0, "missing": 2, "min": None, "max": None,
        })
        channel = series(self.data)[0]
        self.assertEqual(channel.points, ((0, None), (1, None)))
        self.assertEqual(segments(channel), [])

    def test_empty_channel_does_not_affect_observed_zero(self):
        self.data["channels"]["current"] = "A"
        self.data["samples"] = [{"time_s": 0, "current": 0}, {"time_s": 1}]
        channels = analyze(self.data)["channels"]
        self.assertEqual(channels["voltage"]["observed"], 0)
        self.assertEqual(channels["current"], {
            "unit": "A", "observed": 1, "missing": 1, "min": 0, "max": 0,
        })

    def test_empty_telemetry_produces_no_channels(self):
        self.assertEqual(lpg_series([]), [])
        self.assertEqual(obd_series([]), [])
        self.assertEqual(obd_series([{"command": "010C", "records": []}]), [])

    def test_empty_series_has_no_segments_or_layout(self):
        channel = Series("voltage", "V", "Zeit [s]", ())
        self.assertEqual(segments(channel), [])
        with self.assertRaisesRegex(ValueError, "Keine Messpunkte"):
            layout([channel])
        with self.assertRaises(ValueError):
            layout([])
