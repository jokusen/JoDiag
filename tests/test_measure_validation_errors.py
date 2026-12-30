import unittest
from jodiag.measure_import import validate


class MeasureValidationErrorsTests(unittest.TestCase):
    def test_invalid_schema_and_provenance(self):
        base = {
            'schema': 'jodiag.measure.v1',
            'kind': 'recorded',
            'source': 'synthetic example',
            'calibration_status': 'unverified',
            'channels': {'voltage': 'V'},
            'samples': [{'time_s': 0, 'voltage': 1}],
        }
        self.assertEqual(validate(base), base)
        for data in [
            dict(base, schema='jodiag.measure.v2'),
            dict(base, schema=None),
            dict(base, kind='unknown'),
            dict(base, kind=None),
            dict(base, source=''),
            dict(base, source='   '),
            dict(base, source=None),
            dict(base, source=42),
            dict(base, calibration_status=''),
            dict(base, calibration_status='   '),
            dict(base, calibration_status=None),
            dict(base, calibration_status=42),
            dict(base, calibration_status='unknown'),
            dict(base, kind='simulation'),
            dict(base, kind='simulation', calibration_status='documented_by_source'),
        ]:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    validate(data)

    def test_invalid_channels_and_units(self):
        base = {
            'schema': 'jodiag.measure.v1',
            'kind': 'simulation',
            'source': 'synthetic example',
            'calibration_status': 'not_applicable',
            'channels': {'voltage': 'V'},
            'samples': [{'time_s': 0, 'voltage': 1}],
        }
        for data in [
            dict(base, channels={}),
            dict(base, channels={'voltage': 'unknown'}),
            dict(base, channels={'voltage': 'V', '   ': 'A'}),
            dict(base, channels={'voltage': 'V', 1: 'A'}),
            dict(base, samples=[{'time_s': 0, 'voltage': 1, 'current': 2}]),
        ]:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    validate(data)

    def test_missing_negative_and_decreasing_times(self):
        base = {
            'schema': 'jodiag.measure.v1',
            'kind': 'simulation',
            'source': 'synthetic example',
            'calibration_status': 'not_applicable',
            'channels': {'voltage': 'V'},
            'samples': [{'time_s': 0, 'voltage': 1}],
        }
        for samples in [
            [{'voltage': 1}],
            [{'time_s': None, 'voltage': 1}],
            [{'time_s': -0.5, 'voltage': 1}],
            [{'time_s': 2, 'voltage': 1}, {'time_s': 1, 'voltage': 2}],
        ]:
            with self.subTest(samples=samples):
                with self.assertRaises(ValueError):
                    validate(dict(base, samples=samples))

    def test_invalid_numeric_times_and_measurements(self):
        base = {
            'schema': 'jodiag.measure.v1',
            'kind': 'simulation',
            'source': 'synthetic example',
            'calibration_status': 'not_applicable',
            'channels': {'voltage': 'V'},
            'samples': [{'time_s': 0, 'voltage': 1}],
        }
        for value in [True, False, '1.5', float('nan'), float('inf'), -float('inf')]:
            with self.subTest(time_s=value):
                with self.assertRaises(ValueError):
                    validate(dict(base, samples=[{'time_s': value, 'voltage': 1}]))
            with self.subTest(voltage=value):
                with self.assertRaises(ValueError):
                    validate(dict(base, samples=[{'time_s': 0, 'voltage': value}]))

    def test_equal_times_negative_and_missing_measurements(self):
        base = {
            'schema': 'jodiag.measure.v1',
            'kind': 'simulation',
            'source': 'synthetic example',
            'calibration_status': 'not_applicable',
            'channels': {'voltage': 'V'},
            'samples': [{'time_s': 0, 'voltage': 1}],
        }
        for samples in [
            [{'time_s': 1, 'voltage': 1}, {'time_s': 1, 'voltage': 2}],
            [{'time_s': 0, 'voltage': -2.5}],
            [{'time_s': 0, 'voltage': None}],
            [{'time_s': 0}],
        ]:
            with self.subTest(samples=samples):
                data = dict(base, samples=samples)
                self.assertEqual(validate(data)['samples'], samples)
