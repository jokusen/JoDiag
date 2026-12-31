"""Synthetic channel schema regressions: time is metadata, not a reading."""
import unittest
from jodiag.measure_import import validate, series, analyze


def fixture(channels, samples):
    return {"schema":"jodiag.measure.v1", "kind":"simulation", "source":"fixture",
            "calibration_status":"not_applicable", "channels":channels, "samples":samples}


class MeasureChannelSchemaTests(unittest.TestCase):
    def test_reserved_time_name_cannot_be_a_measured_channel(self):
        data=fixture({"time_s":"V"}, [{"time_s":0},{"time_s":2}])
        for reader in (validate,series,analyze):
            with self.subTest(reader=reader.__name__), self.assertRaises(ValueError):
                reader(data)

    def test_malformed_unit_types_are_value_errors(self):
        for unit in ([],["V"],{}, {"unit":"V"},None,False,3):
            data=fixture({"voltage":unit},[{"time_s":0,"voltage":1}])
            with self.subTest(unit=unit),self.assertRaises(ValueError):
                validate(data)

    def test_valid_units_and_missing_readings_are_unchanged(self):
        data=fixture({"voltage":"V","duration":"s"},[{"time_s":0,"voltage":0,"duration":1},
                         {"time_s":1,"voltage":None,"duration":2},{"time_s":2}])
        self.assertIs(validate(data),data)
        voltage,duration=series(data)
        self.assertEqual(voltage.points,((0,0),(1,None),(2,None)))
        self.assertEqual(duration.points,((0,1),(1,2),(2,None)))
        self.assertEqual(analyze(data)["channels"]["voltage"]["observed"],1)
