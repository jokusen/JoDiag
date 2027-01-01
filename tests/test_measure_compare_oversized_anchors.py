"""Synthetic regression tests for oversized manual time anchors."""
import unittest
from unittest.mock import patch

from jodiag import measure_compare
from jodiag.telemetry import Series


class OversizedAnchorTests(unittest.TestCase):
    def setUp(self):
        data = {"kind": "simulation", "source": "synthetic",
                "calibration_status": "unknown"}
        channel = Series("Synthetic", "V", "Zeit seit Sitzungsbeginn [s]",
                         ((0.0, 1.0), (10.0, 2.0)))
        for name, result in (("validate", data), ("obd_series", [channel]),
                             ("series", [channel])):
            mocked = patch.object(measure_compare, name, return_value=result)
            mocked.start()
            self.addCleanup(mocked.stop)

    def prepare(self, **overrides):
        options = dict(obd_kind="simulation", obd_anchor_s=1,
                       measure_anchor_s=1, anchor_note="Synthetic event",
                       confirmed=True)
        options.update(overrides)
        return measure_compare.prepare([], {}, **options)

    def test_oversized_manual_anchors(self):
        for field in ("obd_anchor_s", "measure_anchor_s"):
            for value in (10**1000, -(10**1000)):
                with self.subTest(field=field, negative=value < 0):
                    with self.assertRaisesRegex(ValueError, "Invalid manual time anchor"):
                        self.prepare(**{field: value})

    def test_oversized_second_anchor_coordinates(self):
        for index in (0, 1):
            for value in (10**1000, -(10**1000)):
                anchor = [5, 5]
                anchor[index] = value
                with self.subTest(index=index, negative=value < 0):
                    with self.assertRaisesRegex(ValueError, "Invalid second event"):
                        self.prepare(second_anchor=anchor)

    def test_valid_integer_anchors(self):
        _, metadata = self.prepare(second_anchor=(5, 5))
        self.assertEqual(metadata["alignment"], "manual_two_events")
        self.assertEqual(metadata["time_scale"], 1.0)
