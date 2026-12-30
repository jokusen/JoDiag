import unittest
from jodiag.measure_compare import prepare


class MeasureCompareAnchorBoundaries(unittest.TestCase):
    def test_invalid_first_anchors(self):
        rows = [{"command": "010C", "elapsed_s": t, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        ]} for t in (1, 10, 35)]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": t, "voltage": 0.4} for t in (1, 7, 32)]
        }
        for invalid in (None, True, False, "7", -1, float('nan'), float('inf'), -float('inf')):
            for obd, measure in ((invalid, 7), (10, invalid)):
                with self.subTest(obd=obd, measure=measure):
                    with self.assertRaises(ValueError):
                        prepare(rows, measurement, obd_kind="simulation", confirmed=True,
                                obd_anchor_s=obd, measure_anchor_s=measure, anchor_note="event")
        for obd, measure in ((0.999, 7), (35.001, 7), (10, 0.999), (10, 32.001)):
            with self.subTest(obd=obd, measure=measure):
                with self.assertRaises(ValueError):
                    prepare(rows, measurement, obd_kind="simulation", confirmed=True,
                            obd_anchor_s=obd, measure_anchor_s=measure, anchor_note="event")

    def test_invalid_second_anchors(self):
        rows = [{"command": "010C", "elapsed_s": t, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        ]} for t in (5, 10, 35)]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": t, "voltage": 0.4} for t in (2, 7, 32)]
        }
        for second in (20, "20", {}, [], (20,), (20, 17, 18),
                       (10, 17), (20, 7), (10, 7), (9, 17), (20, 6), (9, 6),
                       (4, 17), (20, 1), (35.001, 32), (35, 32.001)):
            with self.subTest(second=second):
                with self.assertRaises(ValueError):
                    prepare(rows, measurement, obd_kind="simulation", confirmed=True,
                            obd_anchor_s=10, measure_anchor_s=7, anchor_note="event",
                            second_anchor=second)
        for invalid in (None, True, False, "20", -1, float('nan'), float('inf'), -float('inf')):
            for second in ((invalid, 17), (20, invalid)):
                with self.subTest(second=second):
                    with self.assertRaises(ValueError):
                        prepare(rows, measurement, obd_kind="simulation", confirmed=True,
                                obd_anchor_s=10, measure_anchor_s=7, anchor_note="event",
                                second_anchor=second)

    def test_scale_immediately_outside_limits(self):
        rows = [{"command": "010C", "elapsed_s": t, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        ]} for t in (0, 1, 2)]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": t, "voltage": 0.4} for t in (0, 1, 2)]
        }
        for scale in (0.9499999999999998, 1.0500000000000003):
            with self.subTest(scale=scale):
                with self.assertRaises(ValueError):
                    prepare(rows, measurement, obd_kind="simulation", confirmed=True,
                            obd_anchor_s=0, measure_anchor_s=0, anchor_note="event",
                            second_anchor=(scale, 1))

    def test_scale_limits_preserve_values_and_gaps(self):
        record = {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        rows = [
            {"command": "010C", "elapsed_s": 5, "records": [record]},
            {"command": "010C", "elapsed_s": 10, "records": []},
            {"command": "010C", "elapsed_s": 50, "records": [dict(record, value=1250)]}
        ]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": 0, "voltage": -0.4}, {"time_s": 20, "voltage": None},
                        {"time_s": 30, "voltage": 0}, {"time_s": 40},
                        {"time_s": 60, "voltage": 0.8}]
        }
        for second, scale, offset, overlap, expected in (
            ((29, 40), 0.95, -9, [5, 48],
             ((-9, -0.4), (10, None), (19.5, 0), (29, None), (48, 0.8))),
            ([31, 40], 1.05, -11, [5, 50],
             ((-11, -0.4), (10, None), (20.5, 0), (31, None), (52, 0.8)))
        ):
            with self.subTest(scale=scale):
                channels, metadata = prepare(
                    rows, measurement, obd_kind="simulation", confirmed=True,
                    obd_anchor_s=10, measure_anchor_s=20, anchor_note="event",
                    second_anchor=second)
                self.assertEqual(metadata["alignment"], "manual_two_events")
                self.assertEqual(metadata["time_scale"], scale)
                self.assertEqual(metadata["offset_s"], offset)
                self.assertEqual(metadata["overlap_s"], overlap)
                self.assertEqual(metadata["second_anchor"], [second[0], second[1]])
                self.assertEqual(channels[0].points, ((5, 800), (10, None), (50, 1250)))
                self.assertEqual(channels[1].points, expected)
                self.assertEqual(channels[1].label, "Messgerät / voltage")
                self.assertEqual(channels[1].unit, "V")
                self.assertEqual(channels[0].axis, channels[1].axis)

    def test_recording_endpoints_and_single_anchor(self):
        rows = [{"command": "010C", "elapsed_s": t, "records": [
            {"ecu": "7A", "status": "ok", "label": "RPM", "unit": "rpm", "value": v}
        ]} for t, v in ((5, 800), (20, 950), (35, 1100))]
        measurement = {
            "schema": "jodiag.measure.v1", "source": "synthetic", "kind": "simulation",
            "calibration_status": "not_applicable", "channels": {"voltage": "V"},
            "samples": [{"time_s": 2, "voltage": 0.4}, {"time_s": 12},
                        {"time_s": 32, "voltage": 0.9}]
        }
        for obd, measure, second, offset, overlap, expected in (
            (5, 2, (35, 32), 3, [5, 35], ((5, 0.4), (15, None), (35, 0.9))),
            (35, 32, None, 3, [5, 35], ((5, 0.4), (15, None), (35, 0.9))),
            (20, 2, None, 18, [20, 35], ((20, 0.4), (30, None), (50, 0.9))),
            (5, 32, None, -27, [5, 5], ((-25, 0.4), (-15, None), (5, 0.9)))
        ):
            with self.subTest(obd=obd, measure=measure, second=second):
                channels, metadata = prepare(
                    rows, measurement, obd_kind="simulation", confirmed=True,
                    obd_anchor_s=obd, measure_anchor_s=measure, anchor_note="event",
                    second_anchor=second)
                self.assertEqual(metadata["time_scale"], 1.0)
                self.assertEqual(metadata["offset_s"], offset)
                self.assertEqual(metadata["overlap_s"], overlap)
                self.assertEqual(metadata["obd_anchor_s"], obd)
                self.assertEqual(metadata["measure_anchor_s"], measure)
                self.assertEqual(channels[0].points, ((5, 800), (20, 950), (35, 1100)))
                self.assertEqual(channels[1].points, expected)
                if second is None:
                    self.assertEqual(metadata["alignment"], "manual_single_event")
                    self.assertEqual(metadata["second_anchor"], None)
