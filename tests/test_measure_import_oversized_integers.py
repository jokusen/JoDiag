import unittest

from jodiag.measure_import import validate


class TestOversizedIntegers(unittest.TestCase):
    def setUp(self):
        self.data = {
            "schema": "jodiag.measure.v1",
            "kind": "simulation",
            "source": "test",
            "calibration_status": "not_applicable",
            "channels": {"voltage": "V"},
            "samples": [{"time_s": 0, "voltage": 1}],
        }

    def test_oversized_time_raises_value_error(self):
        for value in (10**400, -(10**400)):
            with self.subTest(value=value):
                self.data["samples"][0]["time_s"] = value
                with self.assertRaisesRegex(ValueError, "^Invalid time$"):
                    validate(self.data)

    def test_oversized_measurement_raises_value_error(self):
        for value in (10**400, -(10**400)):
            with self.subTest(value=value):
                self.data["samples"][0]["voltage"] = value
                with self.assertRaisesRegex(ValueError, "^Invalid measurement$"):
                    validate(self.data)

    def test_large_finite_integers_remain_valid(self):
        self.data["samples"] = [{"time_s": 10**300, "voltage": -(10**300)}]
        self.assertIs(validate(self.data), self.data)
