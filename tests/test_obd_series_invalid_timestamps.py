import unittest
from jodiag.telemetry import obd_series


class ObdTimestampTests(unittest.TestCase):
    def test_reject_invalid_elapsed_time(self):
        for elapsed in (-1, float("nan"), float("inf"), float("-inf"), True, "1"):
            with self.subTest(elapsed=elapsed):
                tx = [{"command": "010C", "elapsed_s": elapsed, "records": []}]
                with self.assertRaisesRegex(ValueError, "Invalid or incomplete elapsed time"):
                    obd_series(tx)

    def test_reject_decreasing_elapsed_time(self):
        tx = [{"command": "010C", "elapsed_s": t, "records": []} for t in (0, 2, 1)]
        with self.assertRaisesRegex(ValueError, "Invalid or incomplete elapsed time"):
            obd_series(tx)

    def test_reject_incomplete_elapsed_time(self):
        timed = {"command": "010C", "elapsed_s": 0, "records": []}
        missing = {"command": "010C", "records": []}
        null = {"command": "010C", "elapsed_s": None, "records": []}
        for tx in ([timed, missing], [missing, timed], [timed, null], [null, timed]):
            with self.subTest(transactions=tx):
                with self.assertRaisesRegex(ValueError, "Invalid or incomplete elapsed time"):
                    obd_series(tx)

    def test_accept_equal_elapsed_times(self):
        record = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        tx = [{"command": "010C", "elapsed_s": t, "records": [record]} for t in (0, 0, 1.5)]
        result = obd_series(tx)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].axis, "Zeit seit Sitzungsbeginn [s]")
        self.assertEqual(result[0].points, ((0, 800), (0, 800), (1.5, 800)))
