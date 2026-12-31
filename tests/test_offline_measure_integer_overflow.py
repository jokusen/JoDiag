"""Offline regression tests for numeric validation and missing samples."""
import unittest

from jodiag import measure_compare, measure_import, telemetry


EXTREMES = (10**1000, -(10**1000))


def measurement():
    return {
        "schema": "jodiag.measure.v1",
        "kind": "simulation",
        "source": "offline fixture",
        "calibration_status": "not_applicable",
        "channels": {"voltage": "V"},
        "samples": [
            {"time_s": 0, "voltage": 0},
            {"time_s": 1, "voltage": None},
            {"time_s": 2},
            {"time_s": 3, "voltage": -1.25},
        ],
    }


def transactions():
    return [
        {"elapsed_s": t, "command": "010C", "records": [{
            "status": "ok", "ecu": "ECU", "label": "RPM", "unit": "rpm",
            "value": t, "sensor_trim_pct": None if t == 0 else 0,
        }]}
        for t in (0, 3)
    ]


def compare(**overrides):
    options = dict(obd_kind="simulation", obd_anchor_s=0, measure_anchor_s=0,
                   anchor_note="Shared start", confirmed=True)
    options.update(overrides)
    return measure_compare.prepare(transactions(), measurement(), **options)


class OfflineIntegerOverflowTests(unittest.TestCase):
    def test_import_rejects_extreme_times_and_readings(self):
        for n in EXTREMES:
            for field in ("time_s", "voltage"):
                data = measurement()
                data["samples"][0][field] = n
                for operation in (measure_import.validate, measure_import.series,
                                  measure_import.analyze):
                    with self.subTest(field=field, negative=n < 0, operation=operation.__name__):
                        with self.assertRaises(ValueError):
                            operation(data)

    def test_obd_rejects_extreme_time_value_and_trim(self):
        for n in EXTREMES:
            for field in ("elapsed_s", "value", "sensor_trim_pct"):
                tx = transactions()
                target = tx[0] if field == "elapsed_s" else tx[0]["records"][0]
                target[field] = n
                with self.subTest(field=field, negative=n < 0):
                    with self.assertRaises(ValueError):
                        telemetry.obd_series(tx)

    def test_lpg_rejects_extreme_time_and_value(self):
        channel = next(iter(telemetry.CHANNELS))
        for n in EXTREMES:
            for field in ("time_s", channel):
                row = {"time_s": 0, channel: 0}
                row[field] = n
                with self.subTest(field=field, negative=n < 0):
                    with self.assertRaises(ValueError):
                        telemetry.lpg_series([row])

    def test_plot_rejects_extreme_coordinates_even_at_gaps(self):
        for n in EXTREMES:
            for point in ((n, 0), (0, n), (n, None)):
                s = telemetry.Series("voltage", "V", "time", (point,))
                with self.assertRaises(ValueError):
                    telemetry.segments(s)
                with self.assertRaises(ValueError):
                    telemetry.layout([s])

    def test_compare_rejects_extreme_first_and_second_anchors(self):
        for n in EXTREMES:
            for options in ({"obd_anchor_s": n}, {"measure_anchor_s": n},
                            {"second_anchor": (n, 3)}, {"second_anchor": (3, n)}):
                with self.subTest(options=options):
                    with self.assertRaises(ValueError):
                        compare(**options)

    def test_import_and_comparison_preserve_zero_and_gaps(self):
        data = measurement()
        expected = ((0, 0), (1, None), (2, None), (3, -1.25))
        self.assertIs(measure_import.validate(data), data)
        self.assertNotIn("voltage", data["samples"][2])
        s, = measure_import.series(data)
        self.assertEqual(s.points, expected)
        self.assertEqual(telemetry.segments(s), [((0, 0),), ((3, -1.25),)])
        self.assertEqual(measure_import.analyze(data)["channels"]["voltage"],
                         {"unit": "V", "observed": 2, "missing": 2,
                          "min": -1.25, "max": 0})
        combined, metadata = compare(second_anchor=(3, 3))
        self.assertEqual(combined[-1].points, expected)
        self.assertEqual(metadata["time_scale"], 1.0)
        self.assertFalse(metadata["synchronization_verified"])

    def test_valid_large_integer_is_not_rounded(self):
        value = 2**60 + 1
        data = measurement()
        data["samples"][0]["voltage"] = value
        result = measure_import.series(data)[0].points[0][1]
        self.assertIs(type(result), int)
        self.assertEqual(result, value)
        tx = transactions()
        tx[0]["records"][0]["value"] = value
        primary, trim = telemetry.obd_series(tx)
        self.assertEqual(primary.points, ((0, value), (3, 3)))
        self.assertEqual(trim.points, ((0, None), (3, 0)))

    def test_lpg_preserves_zero_and_missing_samples(self):
        channel = next(iter(telemetry.CHANNELS))
        rows = [{"time_s": 0, channel: 0}, {"time_s": 1, channel: None},
                {"time_s": 2}]
        s, = telemetry.lpg_series(rows)
        self.assertEqual(s.points, ((0, 0), (1, None), (2, None)))

    def test_nonfinite_values_and_booleans_remain_invalid(self):
        for value in (True, False, float("nan"), float("inf"), -float("inf")):
            data = measurement()
            data["samples"][0]["voltage"] = value
            with self.assertRaises(ValueError):
                measure_import.validate(data)
            with self.assertRaises(ValueError):
                compare(obd_anchor_s=value)
            tx = transactions()
            tx[0]["records"][0]["value"] = value
            with self.assertRaises(ValueError):
                telemetry.obd_series(tx)
