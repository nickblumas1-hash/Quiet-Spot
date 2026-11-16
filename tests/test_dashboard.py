"""Check dashboard annotations, measured FPS, and window controls without a GUI."""

import unittest
from unittest.mock import patch

import numpy as np

from detection.detector import PersonDetection
from ui.dashboard import Dashboard


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.clock = patch("ui.dashboard.perf_counter", return_value=100.0).start()
        self.named_window = patch("ui.dashboard.cv2.namedWindow").start()
        self.show = patch("ui.dashboard.cv2.imshow").start()
        self.wait = patch("ui.dashboard.cv2.waitKey", return_value=-1).start()
        self.visible = patch("ui.dashboard.cv2.getWindowProperty", return_value=1).start()
        self.destroy = patch("ui.dashboard.cv2.destroyAllWindows").start()
        self.addCleanup(patch.stopall)
        self.frame = np.zeros((150, 500, 3), dtype=np.uint8)
        self.dashboard = Dashboard("Test dashboard")

    def test_shows_boxes_count_crowd_and_fps_without_changing_source(self):
        self.dashboard.start()
        self.clock.return_value = 100.25
        person = PersonDetection((100, 80, 140, 130), 0.9)
        with patch("utils.visualization.cv2.putText") as text:
            self.assertTrue(self.dashboard.show(self.frame, [person], 1, "Low"))
        self.assertEqual(
            [call.args[1] for call in text.call_args_list],
            ["Person 90%", "People: 1 | Crowd: Low", "FPS: 4.0"],
        )
        self.assertEqual(self.show.call_args.args[0], "Test dashboard")
        annotated = self.show.call_args.args[1]
        np.testing.assert_array_equal(annotated[80, 100], [0, 0, 255])
        self.assertFalse(self.frame.any())

    def test_fps_averages_frame_durations_instead_of_instantaneous_rates(self):
        self.dashboard.start()
        for timestamp, expected in ((100.25, 4.0), (101.0, 2.0)):
            self.clock.return_value = timestamp
            self.dashboard.show(self.frame, [], 0, "Low")
            self.assertAlmostEqual(self.dashboard.fps, expected)

    def test_fps_uses_only_the_latest_30_frame_durations(self):
        self.dashboard.start()
        self.clock.return_value = 101.0
        self.dashboard.show(self.frame, [], 0, "Low")
        for i in range(1, 31):
            self.clock.return_value = 101.0 + i * 0.25
            self.dashboard.show(self.frame, [], 0, "Low")
        self.assertAlmostEqual(self.dashboard.fps, 4.0)

    def test_equal_clock_readings_do_not_divide_by_zero(self):
        self.dashboard.start()
        self.dashboard.show(self.frame, [], 0, "Low")
        self.assertEqual(self.dashboard.fps, 0.0)

    def test_quit_keys_and_window_close(self):
        self.dashboard.start()
        for key, visible in ((ord("q"), 1), (ord("Q"), 1), (27, 1), (-1, 0)):
            with self.subTest(key=key, visible=visible):
                self.wait.return_value = key
                self.visible.return_value = visible
                self.assertFalse(self.dashboard.show(self.frame, [], 0, "Low"))

    def test_start_reuses_window_and_restart_resets_timing(self):
        self.dashboard.start()
        self.dashboard.start()
        self.named_window.assert_called_once()
        self.clock.return_value = 100.25
        self.dashboard.show(self.frame, [], 0, "Low")
        self.dashboard.close()
        self.clock.return_value = 200.0
        self.dashboard.start()
        self.clock.return_value = 200.5
        self.dashboard.show(self.frame, [], 0, "Low")
        self.assertAlmostEqual(self.dashboard.fps, 2.0)

    def test_show_requires_start_and_close_is_safe_before_start(self):
        self.dashboard.close()
        self.dashboard.close()
        with self.assertRaisesRegex(RuntimeError, "not started"):
            self.dashboard.show(self.frame, [], 0, "Low")


if __name__ == "__main__":
    unittest.main()
