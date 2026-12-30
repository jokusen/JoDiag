import unittest
from jodiag.measure_import import validate


class MeasureValidationLimitsTests(unittest.TestCase):
    def test_channel_count(self):
        base = {
            "schema": "jodiag.measure.v1", "kind": "simulation",
            "source": "synthetic", "calibration_status": "not_applicable",
            "samples": [{"time_s": 0}],
        }
        for count in (1, 64):
            with self.subTest(count=count):
                channels = {"ch" + str(i): "V" for i in range(count)}
                data = dict(base, channels=channels)
                self.assertEqual(len(validate(data)["channels"]), count)
        for count in (0, 65):
            with self.subTest(count=count):
                channels = {"ch" + str(i): "V" for i in range(count)}
                with self.assertRaises(ValueError):
                    validate(dict(base, channels=channels))

    def test_sample_count(self):
        base = {
            "schema": "jodiag.measure.v1", "kind": "simulation",
            "source": "synthetic", "calibration_status": "not_applicable",
            "channels": {"a": "V"},
        }
        for count in (1, 100000):
            with self.subTest(count=count):
                samples = [{"time_s": i, "a": 0} for i in range(count)]
                data = dict(base, samples=samples)
                self.assertEqual(len(validate(data)["samples"]), count)
        for count in (0, 100001):
            with self.subTest(count=count):
                samples = [{"time_s": i, "a": 0} for i in range(count)]
                with self.assertRaises(ValueError):
                    validate(dict(base, samples=samples))

    def test_channel_name_length(self):
        base = {
            "schema": "jodiag.measure.v1", "kind": "simulation",
            "source": "synthetic", "calibration_status": "not_applicable",
            "samples": [{"time_s": 0}],
        }
        name = "a" * 100
        data = dict(base, channels={name: "V"})
        self.assertEqual(validate(data)["channels"], {name: "V"})
        for length in (0, 101):
            with self.subTest(length=length):
                name = "a" * length
                with self.assertRaises(ValueError):
                    validate(dict(base, channels={name: "V"}))

    def test_projected_point_count(self):
        base = {
            "schema": "jodiag.measure.v1", "kind": "simulation",
            "source": "synthetic", "calibration_status": "not_applicable",
            "channels": {"ch" + str(i): "V" for i in range(20)},
        }
        samples = [{"time_s": i, "ch0": 0} for i in range(50000)]
        result = validate(dict(base, samples=samples))
        self.assertEqual(len(result["channels"]) * len(result["samples"]), 1000000)
        samples = [{"time_s": i, "ch0": 0} for i in range(50001)]
        with self.assertRaises(ValueError):
            validate(dict(base, samples=samples))
