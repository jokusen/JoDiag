import unittest
from jodiag.measure_compare import prepare


class NonfiniteTimeTests(unittest.TestCase):
    def test_rejects_overflow_after_time_shift(self):
        rows = [{"command": "010C", "elapsed_s": 1e308, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}]}]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": 0, "voltage": 1}, {"time_s": 1e308, "voltage": 2}]}
        with self.assertRaises(ValueError):
            prepare(rows, measurement, obd_kind="simulation", obd_anchor_s=1e308,
                    measure_anchor_s=0, anchor_note="synthetic event", confirmed=True)

    def test_rejects_scaled_overflow_with_missing_value(self):
        rows = [
            {"command": "010C", "elapsed_s": 0, "records": [
                {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}]},
            {"command": "010C", "elapsed_s": 104, "records": [
                {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 900}]}]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": 0, "voltage": 1}, {"time_s": 100, "voltage": 2},
                        {"time_s": 1.79e308, "voltage": None}]}
        with self.assertRaises(ValueError):
            prepare(rows, measurement, obd_kind="simulation", obd_anchor_s=0,
                    measure_anchor_s=0, anchor_note="synthetic events", confirmed=True,
                    second_anchor=(104, 100))

    def test_preserves_large_finite_times(self):
        rows = [{"command": "010C", "elapsed_s": 1e308, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}]}]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": 0, "voltage": 1}, {"time_s": 5e307, "voltage": None}]}
        combined, metadata = prepare(rows, measurement, obd_kind="simulation",
                                     obd_anchor_s=1e308, measure_anchor_s=0,
                                     anchor_note="synthetic event", confirmed=True)
        self.assertEqual(combined[1].points, ((1e308, 1), (1.5e308, None)))
        self.assertEqual(metadata["offset_s"], 1e308)
        self.assertEqual(metadata["overlap_s"], [1e308, 1e308])
