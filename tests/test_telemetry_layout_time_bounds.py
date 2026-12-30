import unittest
from jodiag.telemetry import layout, Series


class LayoutTimeBoundsTests(unittest.TestCase):
    def test_identical_timestamps_extend_upper_bound_by_one(self):
        for t in (0, 7.5):
            with self.subTest(timestamp=t):
                channel = Series("Voltage", "V", "Zeit [s]", ((t, 12), (t, 13)))
                bounds, runs = layout([channel])
                self.assertEqual(bounds, (t, t + 1))
                self.assertEqual(runs, [[((t, 12), (t, 13))]])

    def test_missing_endpoints_set_bounds_across_unequal_channels(self):
        axis = "Zeit [s]"
        voltage = Series("Voltage", "V", axis, ((2, None), (4, 12), (6, 13)))
        current = Series("Current", "A", axis, ((5, 3), (11, None)))
        missing = Series("Temperature", "°C", axis, ((3, None), (5, None), (7, None), (9, None)))
        bounds, runs = layout([voltage, current, missing])
        self.assertEqual(bounds, (2, 11))
        self.assertEqual(runs, [[((4, 12), (6, 13))], [((5, 3),)], []])

    def test_fully_missing_channel_extends_both_bounds(self):
        axis = "Zeit [s]"
        measured = Series("Voltage", "V", axis, ((4, 12), (6, 13)))
        missing = Series("Current", "A", axis, ((1, None), (5, None), (10, None)))
        bounds, runs = layout([missing, measured])
        self.assertEqual(bounds, (1, 10))
        self.assertEqual(runs, [[], [((4, 12), (6, 13))]])

    def test_no_timestamps_raises_value_error(self):
        channel = Series("Voltage", "V", "Zeit [s]", ())
        with self.assertRaises(ValueError):
            layout([channel])
