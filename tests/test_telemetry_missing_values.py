import unittest
from jodiag.telemetry import Series, segments


class TelemetryMissingValuesTests(unittest.TestCase):
    def test_missing_values_split_runs_and_preserve_zero(self):
        series = Series("rpm", "rpm", "Zeit [s]", (
            (0, 800), (1, 0), (2, None), (3, 900), (4, 950),
            (5, None), (6, 1000),
        ))
        self.assertEqual(segments(series), [
            ((0, 800), (1, 0)),
            ((3, 900), (4, 950)),
            ((6, 1000),),
        ])

    def test_leading_trailing_and_consecutive_gaps(self):
        series = Series("rpm", "rpm", "Zeit [s]", (
            (0, None), (1, 800), (2, None), (3, None),
            (4, 900), (5, None),
        ))
        self.assertEqual(segments(series), [((1, 800),), ((4, 900),)])

    def test_all_missing_values_produce_no_runs(self):
        series = Series("rpm", "rpm", "Zeit [s]", ((0, None), (1, None)))
        self.assertEqual(segments(series), [])

    def test_empty_series_produces_no_runs(self):
        series = Series("rpm", "rpm", "Zeit [s]", ())
        self.assertEqual(segments(series), [])

    def test_complete_series_stays_together(self):
        points = ((0, 800), (1, 850), (2, 900))
        series = Series("rpm", "rpm", "Zeit [s]", points)
        self.assertEqual(segments(series), [points])
