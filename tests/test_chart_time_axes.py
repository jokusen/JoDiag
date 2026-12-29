"""Regression tests for the shared time axis in the multi-channel chart."""
import unittest
from itertools import permutations

from jodiag.telemetry import layout, lpg_series, obd_series


class ChartTimeAxisTests(unittest.TestCase):
    def setUp(self):
        def rpm(value):
            return {"command": "010C", "records": [
                {"ecu": "7E8", "status": "ok", "label": "rpm",
                 "unit": "rpm", "value": value}
            ]}

        transactions = [rpm(800), rpm(900)]
        self.indexed, = obd_series(transactions)
        self.timed, = obd_series([
            dict(tx, elapsed_s=i) for i, tx in enumerate(transactions)
        ])
        self.lpg, = lpg_series([
            {"time_s": 0, "rpm": 800}, {"time_s": 1, "rpm": 900}
        ])

    def test_equal_coordinates_do_not_make_different_axes_compatible(self):
        for left, right in permutations((self.indexed, self.timed, self.lpg), 2):
            with self.subTest(left=left.axis, right=right.axis):
                self.assertEqual(left.points, right.points)
                self.assertNotEqual(left.axis, right.axis)
                with self.assertRaisesRegex(ValueError, "Unterschiedliche Zeitachsen"):
                    layout([left, right])

    def test_incompatible_channel_rejected_even_after_compatible_pair(self):
        channels = lpg_series([
            {"time_s": 0, "rpm": 800, "gas_pressure_absolute_kpa": 200},
            {"time_s": 2, "rpm": 900, "gas_pressure_absolute_kpa": 210},
        ])
        self.assertEqual(len(channels), 2)
        bounds, runs = layout(channels)
        self.assertEqual(bounds, (0, 2))
        self.assertEqual(runs, [[channel.points] for channel in channels])
        for extra in (self.indexed, self.timed):
            with self.subTest(extra=extra.axis):
                with self.assertRaisesRegex(ValueError, "Unterschiedliche Zeitachsen"):
                    layout([*channels, extra])
