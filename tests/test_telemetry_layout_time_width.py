import unittest
from jodiag.telemetry import Series,layout


class TelemetryLayoutTimeWidthTests(unittest.TestCase):
    def test_reject_overflowing_width(self):
        s=Series("RPM","rpm","Zeit [s]",((-1e308,800),(1e308,900)))
        with self.assertRaises(ValueError):
            layout([s])

    def test_reject_unrepresentable_single_point_width(self):
        s=Series("RPM","rpm","Zeit [s]",((1e308,800),))
        with self.assertRaises(ValueError):
            layout([s])

    def test_reject_infinite_missing_sample_bound(self):
        s=Series("RPM","rpm","Zeit [s]",((0,800),(float("inf"),None)))
        with self.assertRaises(ValueError):
            layout([s])

    def test_equal_times_keep_unit_width(self):
        s=Series("RPM","rpm","Zeit [s]",((2.5,800),(2.5,900)))
        self.assertEqual(layout([s]),((2.5,3.5),[[s.points]]))

    def test_large_finite_width_is_preserved(self):
        s=Series("RPM","rpm","Zeit [s]",((1e307,800),(1e308,900)))
        self.assertEqual(layout([s]),((1e307,1e308),[[s.points]]))
