"""Check that the rolling median steadies counts without hiding real changes."""

import unittest

from detection.smoother import CountSmoother


class CountSmootherTests(unittest.TestCase):
    def test_single_frame_outliers_are_ignored(self):
        smoother = CountSmoother(5)
        results = [smoother.add(count) for count in (4, 4, 4, 0, 4, 9, 4)]
        # A one-frame drop to 0 or spike to 9 never reaches the output.
        self.assertEqual(results[2:], [4, 4, 4, 4, 4])

    def test_sustained_change_is_followed_within_the_window(self):
        smoother = CountSmoother(5)
        for _ in range(5):
            smoother.add(2)
        results = [smoother.add(7) for _ in range(3)]
        self.assertEqual(results[-1], 7)

    def test_first_frame_is_returned_as_is(self):
        self.assertEqual(CountSmoother(5).add(3), 3)

    def test_window_of_one_disables_smoothing(self):
        smoother = CountSmoother(1)
        self.assertEqual([smoother.add(c) for c in (1, 8, 0)], [1, 8, 0])

    def test_invalid_inputs_are_rejected(self):
        for window in (0, -1, 2.5, "5"):
            with self.subTest(window=window), self.assertRaises(ValueError):
                CountSmoother(window)
        smoother = CountSmoother(3)
        for count in (-1, 1.5, None):
            with self.subTest(count=count), self.assertRaises(ValueError):
                smoother.add(count)


if __name__ == "__main__":
    unittest.main()
