"""Regression: interleaved OBD commands retain global elapsed times and gaps."""
import unittest

from jodiag.telemetry import Series, obd_series


class ObdSeriesInterleavedTimeTests(unittest.TestCase):
    def test_interleaved_commands_use_global_elapsed_time(self):
        rpm = {"ecu": "7E8", "status": "ok", "label": "RPM",
               "unit": "rpm", "value": 800}
        speed = {"ecu": "7E8", "status": "ok", "label": "Speed",
                 "unit": "km/h", "value": 0}
        transactions = [
            {"command": "010C", "elapsed_s": 0.0, "records": [rpm]},
            {"command": "010D", "elapsed_s": 0.5, "records": [speed]},
            {"command": "010C", "elapsed_s": 1.0,
             "records": [dict(rpm, status="negative_response", value=999)]},
            {"command": "010D", "elapsed_s": 1.5, "records": []},
            {"command": "010C", "elapsed_s": 2.0,
             "records": [dict(rpm, value=900)]},
            {"command": "010D", "elapsed_s": 2.5,
             "records": [dict(speed, value=40)]},
        ]
        axis = "Zeit seit Sitzungsbeginn [s]"
        self.assertEqual(obd_series(transactions), [
            Series("7E8 / RPM", "rpm", axis,
                   ((0.0, 800), (1.0, None), (2.0, 900))),
            Series("7E8 / Speed", "km/h", axis,
                   ((0.5, 0), (1.5, None), (2.5, 40))),
        ])


if __name__ == "__main__":
    unittest.main()
