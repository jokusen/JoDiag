import unittest
from jodiag.telemetry import segments, Series


class TelemetrySegmentsExtremesTests(unittest.TestCase):
    def test_leading_consecutive_and_trailing_gaps(self):
        points = (
            (0, None), (1, None),
            (2, -3.5), (2, 0), (3, 4),
            (4, None), (5, None),
            (6, -1),
            (7, None), (8, None),
            (9, 0), (9, -2),
            (10, None), (11, None),
        )
        series = Series('Voltage', 'V', 'Time [s]', points)
        self.assertEqual(segments(series), [
            ((2, -3.5), (2, 0), (3, 4)),
            ((6, -1),),
            ((9, 0), (9, -2)),
        ])

    def test_isolated_points_between_gaps(self):
        points = (
            (0, None), (1, 0), (2, None),
            (2, -4), (2, None), (3, 5), (4, None),
        )
        series = Series('Voltage', 'V', 'Time [s]', points)
        self.assertEqual(segments(series), [
            ((1, 0),), ((2, -4),), ((3, 5),),
        ])

    def test_final_run_without_trailing_gap(self):
        points = ((0, -2), (0, 0), (1, None), (2, 3), (2, -1))
        series = Series('Voltage', 'V', 'Time [s]', points)
        self.assertEqual(segments(series), [
            ((0, -2), (0, 0)), ((2, 3), (2, -1)),
        ])

    def test_all_missing(self):
        for points in ((), ((0, None),), ((0, None), (1, None), (1, None))):
            with self.subTest(points=points):
                series = Series('Voltage', 'V', 'Time [s]', points)
                self.assertEqual(segments(series), [])

    def test_nonfinite_coordinates(self):
        for value in (float('nan'), float('inf'), -float('inf')):
            for point in ((value, 0), (1, value)):
                with self.subTest(point=point):
                    points = ((0, -1), (0, None), point, (2, 3))
                    series = Series('Voltage', 'V', 'Time [s]', points)
                    with self.assertRaises(ValueError):
                        segments(series)
