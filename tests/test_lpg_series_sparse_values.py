import unittest
from jodiag.telemetry import lpg_series, Series


class LpgSeriesSparseValuesTests(unittest.TestCase):
    def test_sparse_known_channels(self):
        rows = [
            {"time_s": 0.25, "fuel_mode": "lpg", "stft_pct": -4.5, "rpm": 800},
            {"time_s": 1.5, "gas_temperature_c": -12.5, "unknown": 42},
            {"time_s": 3.75, "rpm": None, "gas_temperature_c": 0, "stft_pct": 0},
            {"time_s": 6.0, "rpm": 0, "gas_temperature_c": None, "stft_pct": None},
        ]
        self.assertEqual(lpg_series(rows), [
            Series("rpm", "rpm", "Zeit [s]",
                   ((0.25, 800), (1.5, None), (3.75, None), (6.0, 0))),
            Series("gas_temperature_c", "°C", "Zeit [s]",
                   ((0.25, None), (1.5, -12.5), (3.75, 0), (6.0, None))),
            Series("stft_pct", "%", "Zeit [s]",
                   ((0.25, -4.5), (1.5, None), (3.75, 0), (6.0, None))),
        ])

    def test_channel_present_only_as_none(self):
        rows = [
            {"time_s": 2.0},
            {"time_s": 4.5, "battery_v": None},
            {"time_s": 8.0},
        ]
        self.assertEqual(lpg_series(rows), [
            Series("battery_v", "V", "Zeit [s]",
                   ((2.0, None), (4.5, None), (8.0, None))),
        ])

    def test_empty_or_no_known_channels(self):
        for rows in ([], [{"time_s": 0}],
                     [{"time_s": 1.25, "fuel_mode": "lpg", "unknown": 99}]):
            with self.subTest(rows=rows):
                self.assertEqual(lpg_series(rows), [])
