import unittest
from jodiag.telemetry import obd_series, Series


class ObdSeriesSampleErrorsTests(unittest.TestCase):
    def test_duplicate_channel(self):
        base = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        for value in (800, 900):
            with self.subTest(value=value):
                tx = {"command": "010C", "records": [base, dict(base, value=value)]}
                with self.assertRaises(ValueError):
                    obd_series([tx])

    def test_duplicate_trim_channel(self):
        base = {"ecu": "7E8", "status": "ok", "label": "O2", "unit": "V", "value": 0.5}
        sensor = dict(base, sensor_trim_pct=2.5)
        trim = dict(base, label="O2 / Gemischkorrektur", unit="%", value=3.0)
        for records in ([trim, sensor], [sensor, trim]):
            with self.subTest(records=records):
                with self.assertRaises(ValueError):
                    obd_series([{"command": "0114", "records": records}])

    def test_invalid_sample(self):
        base = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        for value in (True, False, None, "800", "invalid", float('nan'), float('inf'), -float('inf')):
            with self.subTest(value=value):
                row = dict(base, value=value)
                with self.assertRaises(ValueError):
                    obd_series([{"command": "010C", "records": [row]}])

    def test_invalid_sensor_trim(self):
        base = {"ecu": "7E8", "status": "ok", "label": "O2", "unit": "V", "value": 0.5}
        for trim in (True, False, "2.5", "invalid", float('nan'), float('inf'), -float('inf')):
            with self.subTest(trim=trim):
                row = dict(base, sensor_trim_pct=trim)
                with self.assertRaises(ValueError):
                    obd_series([{"command": "0114", "records": [row]}])

    def test_none_trim_preserves_both_channels(self):
        base = {"ecu": "7E8", "status": "ok", "label": "O2", "unit": "V", "value": 0.5}
        tx = [{"command": "0114", "records": [dict(base, sensor_trim_pct=None)]},
              {"command": "0114", "records": [dict(base, value=0.7, sensor_trim_pct=-2.5)]}]
        self.assertEqual(obd_series(tx), [
            Series("7E8 / O2", "V", "Abfrageindex", ((0, 0.5), (1, 0.7))),
            Series("7E8 / O2 / Gemischkorrektur", "%", "Abfrageindex", ((0, None), (1, -2.5))),
        ])

    def test_failed_and_valueless_responses_are_skipped(self):
        base = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm"}
        failed = dict(base, status="negative_response", value=900)
        invalid = dict(base, status="error", value=False, sensor_trim_pct="invalid")
        tx = {"command": "010C", "records": [failed, invalid, base]}
        self.assertEqual(obd_series([tx]), [])
        mixed = dict(tx, records=[failed, invalid, base, dict(base, value=800)])
        self.assertEqual(obd_series([mixed]), [
            Series("7E8 / RPM", "rpm", "Abfrageindex", ((0, 800),)),
        ])

    def test_gaps_only_for_same_command(self):
        rpm = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        speed = dict(rpm, label="Speed", unit="km/h", value=30)
        failed = dict(rpm, status="negative_response", value=999)
        tx = [
            {"command": "010C", "records": [rpm]},
            {"command": "010D", "records": [speed]},
            {"command": "010C", "records": [failed]},
            {"command": "010D", "records": []},
            {"command": "010C", "records": [dict(rpm, value=900)]},
            {"command": "010D", "records": [dict(speed, value=40)]},
        ]
        self.assertEqual(obd_series(tx), [
            Series("7E8 / RPM", "rpm", "Abfrageindex", ((0, 800), (2, None), (4, 900))),
            Series("7E8 / Speed", "km/h", "Abfrageindex", ((1, 30), (3, None), (5, 40))),
        ])

    def test_same_label_with_different_pid_or_unit_keeps_separate_series(self):
        base = {"ecu": "7E8", "status": "ok", "label": "RPM", "unit": "rpm", "value": 800}
        failed = dict(base, status="negative_response", value=999)
        other_unit = dict(base, unit="rpm/s", value=1000)
        other_failed = dict(other_unit, status="negative_response", value=1999)

        pid_tx = [
            {"command": "010C", "records": [base]},
            {"command": "010D", "records": [dict(base, value=900)]},
            {"command": "010C", "records": [failed]},
            {"command": "010D", "records": [failed]},
            {"command": "010C", "records": [dict(base, value=1000)]},
            {"command": "010D", "records": [dict(base, value=901)]},
        ]
        self.assertEqual(obd_series(pid_tx), [
            Series("7E8 / RPM", "rpm", "Abfrageindex", ((0, 800), (2, None), (4, 1000))),
            Series("7E8 / RPM", "rpm", "Abfrageindex", ((1, 900), (3, None), (5, 901))),
        ])

        unit_tx = [
            {"command": "010C", "records": [base, other_unit]},
            {"command": "010C", "records": [failed, dict(other_unit, value=1100)]},
            {"command": "010C", "records": [dict(base, value=900), other_failed]},
        ]
        self.assertEqual(obd_series(unit_tx), [
            Series("7E8 / RPM", "rpm", "Abfrageindex", ((0, 800), (1, None), (2, 900))),
            Series("7E8 / RPM", "rpm/s", "Abfrageindex", ((0, 1000), (1, 1100), (2, None))),
        ])
