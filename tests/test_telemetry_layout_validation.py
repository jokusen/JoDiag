import unittest
from jodiag.telemetry import Series, layout


class LayoutValidationTests(unittest.TestCase):
    def test_rejects_empty_channel_list(self):
        with self.assertRaises(ValueError):
            layout([])

    def test_rejects_five_channels(self):
        channels = [
            Series("A", "V", "Zeit [s]", ((0, 1),)),
            Series("B", "V", "Zeit [s]", ((0, 2),)),
            Series("C", "V", "Zeit [s]", ((0, 3),)),
            Series("D", "V", "Zeit [s]", ((0, 4),)),
            Series("E", "V", "Zeit [s]", ((0, 5),)),
        ]
        with self.assertRaises(ValueError):
            layout(channels)

    def test_rejects_different_time_axes(self):
        timed = Series("A", "V", "Zeit [s]", ((0, 1), (1, 2)))
        indexed = Series("B", "V", "Abfrageindex", ((0, 3), (1, 4)))
        with self.assertRaises(ValueError):
            layout([timed, indexed])

    def test_accepts_one_channel(self):
        channel = Series("A", "V", "Zeit [s]", ((0, 1), (2, 3)))
        result = layout([channel])
        self.assertEqual(result[0], (0, 2))
        self.assertEqual(result[1], [[((0, 1), (2, 3))]])

    def test_accepts_four_channels_on_shared_axis(self):
        channels = [
            Series("A", "V", "Zeit [s]", ((0, 1),)),
            Series("B", "V", "Zeit [s]", ((1, 2),)),
            Series("C", "V", "Zeit [s]", ((2, 3),)),
            Series("D", "V", "Zeit [s]", ((3, 4),)),
        ]
        result = layout(channels)
        self.assertEqual(result[0], (0, 3))
        self.assertEqual(result[1], [[((0, 1),)], [((1, 2),)], [((2, 3),)], [((3, 4),)]])
