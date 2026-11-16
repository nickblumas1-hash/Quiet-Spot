"""Exercise camera ownership and preview exits without accessing real hardware."""

import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import app
from camera.cameraHandler import CameraHandler


class CameraTests(unittest.TestCase):
    def setUp(self):
        self.capture = Mock()
        self.capture.isOpened.return_value = True
        self.frame = np.zeros((2, 2, 3), dtype=np.uint8)
        self.capture.read.return_value = (True, self.frame)
        self.video_capture = patch(
            "camera.cameraHandler.cv2.VideoCapture", return_value=self.capture
        ).start()
        self.addCleanup(patch.stopall)

    def test_default_camera_and_frame(self):
        with CameraHandler() as camera:
            self.assertIs(camera.read_frame(), self.frame)
        self.video_capture.assert_called_once_with(0)
        self.capture.release.assert_called_once()

    def test_start_and_release_are_idempotent_and_can_restart(self):
        camera = CameraHandler(2)
        camera.start()
        camera.start()
        self.video_capture.assert_called_once_with(2)
        camera.release()
        camera.release()
        self.capture.release.assert_called_once()
        camera.start()
        self.assertEqual(self.video_capture.call_count, 2)
        camera.release()
        self.assertEqual(self.capture.release.call_count, 2)

    def test_failed_open_releases_camera(self):
        self.capture.isOpened.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Cannot open camera 0"):
            with CameraHandler():
                self.fail("An unavailable camera should not enter the context")
        self.capture.release.assert_called_once()

    def test_read_requires_start(self):
        with self.assertRaisesRegex(RuntimeError, "not started"):
            CameraHandler().read_frame()

    def test_failed_or_empty_frame_releases_camera(self):
        for result in ((False, None), (True, None), (True, np.array([]))):
            with self.subTest(result=result):
                self.capture.release.reset_mock()
                self.capture.read.return_value = result
                with self.assertRaisesRegex(RuntimeError, "Cannot read a frame"):
                    with CameraHandler() as camera:
                        camera.read_frame()
                self.capture.release.assert_called_once()

    def test_processing_exception_releases_camera(self):
        with self.assertRaisesRegex(ValueError, "processing failed"):
            with CameraHandler():
                raise ValueError("processing failed")
        self.capture.release.assert_called_once()


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.camera = Mock()
        self.handler = patch("app.CameraHandler").start()
        self.handler.return_value.__enter__.return_value = self.camera
        self.named_window = patch("app.cv2.namedWindow").start()
        self.show = patch("app.cv2.imshow").start()
        self.wait = patch("app.cv2.waitKey", return_value=ord("q")).start()
        self.visible = patch("app.cv2.getWindowProperty", return_value=1).start()
        self.destroy = patch("app.cv2.destroyAllWindows").start()
        self.addCleanup(patch.stopall)

    def assert_cleaned_up(self):
        self.handler.return_value.__exit__.assert_called_once()
        self.destroy.assert_called_once()

    def test_continuous_frames_until_quit(self):
        self.wait.side_effect = [-1, -1, ord("q")]
        app.run_preview()
        self.handler.assert_called_once_with(0)
        self.assertEqual(self.camera.read_frame.call_count, 3)
        self.assertEqual(self.show.call_count, 3)
        self.assert_cleaned_up()

    def test_escape_uppercase_quit_and_window_close(self):
        for key, visible in ((27, 1), (ord("Q"), 1), (-1, 0)):
            with self.subTest(key=key, visible=visible):
                self.handler.return_value.__exit__.reset_mock()
                self.destroy.reset_mock()
                self.wait.return_value = key
                self.visible.return_value = visible
                app.run_preview(1)
                self.assert_cleaned_up()

    def test_read_error_or_interrupt_cleans_up(self):
        for error in (RuntimeError("disconnected"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                self.handler.return_value.__exit__.reset_mock()
                self.destroy.reset_mock()
                self.camera.read_frame.side_effect = error
                with self.assertRaises(type(error)):
                    app.run_preview()
                self.assert_cleaned_up()

    def test_display_error_cleans_up(self):
        self.show.side_effect = cv2.error("display failed")
        with self.assertRaises(cv2.error):
            app.run_preview()
        self.assert_cleaned_up()

    def test_failed_start_cleans_up_windows(self):
        self.handler.return_value.__enter__.side_effect = RuntimeError("unavailable")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            app.run_preview()
        self.destroy.assert_called_once()

    def test_main_reports_camera_error_and_nonzero_status(self):
        self.camera.read_frame.side_effect = RuntimeError("disconnected")
        with patch("sys.stderr") as stderr, patch("builtins.print") as output:
            self.assertEqual(app.main(["--camera", "2"]), 1)
        self.handler.assert_called_once_with(2)
        output.assert_any_call("Webcam error: disconnected", file=stderr)
        self.assert_cleaned_up()


if __name__ == "__main__":
    unittest.main()
