"""Exercise camera ownership and preview exits without accessing real hardware."""

import unittest
from unittest.mock import ANY, Mock, patch

import cv2
import numpy as np

import app
from camera.cameraHandler import CAMERA_BACKENDS, CameraHandler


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
        if app.CAMERA_BACKEND == "auto":
            self.video_capture.assert_called_once_with(0)
        else:
            self.video_capture.assert_called_once_with(0, CAMERA_BACKENDS[app.CAMERA_BACKEND])
        self.capture.set.assert_any_call(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.capture.set.assert_any_call(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        self.capture.release.assert_called_once()

    def test_start_and_release_are_idempotent_and_can_restart(self):
        camera = CameraHandler(2, backend="auto")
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

    def test_external_usb_camera_with_explicit_backend_and_capture_settings(self):
        with CameraHandler(1, width=1920, height=1080, fps=60, backend="dshow") as camera:
            self.assertIs(camera.read_frame(), self.frame)
        self.video_capture.assert_called_once_with(1, cv2.CAP_DSHOW)
        self.capture.set.assert_any_call(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.capture.set.assert_any_call(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
        self.capture.set.assert_any_call(cv2.CAP_PROP_FPS, 60)
        self.capture.release.assert_called_once()

    def test_unsupported_capture_settings_keep_camera_usable(self):
        self.capture.set.return_value = False
        with CameraHandler(1) as camera:
            self.assertIs(camera.read_frame(), self.frame)

    def test_invalid_capture_options_do_not_open_camera(self):
        for options in ({"camera_index": -1}, {"width": 0}, {"height": -1},
                        {"fps": 0}, {"backend": "unknown"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                CameraHandler(**options)
        self.video_capture.assert_not_called()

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
        self.detector = patch("app.PersonDetector").start()
        self.detector.return_value.detect.return_value = []
        self.draw = patch("ui.dashboard.draw_detections").start()
        self.status = patch("ui.dashboard.draw_crowd_status").start()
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
        self.handler.assert_called_once_with(0, width=1280, height=720, fps=30, backend=app.CAMERA_BACKEND)
        self.assertEqual(self.camera.read_frame.call_count, 3)
        self.assertEqual(self.show.call_count, 3)
        self.detector.assert_called_once_with(
            confidence=0.5, model_path="yolo11n.pt", device="auto", image_size=640, iou=0.45,
        )
        self.assertEqual(self.detector.return_value.detect.call_count, 3)
        self.detector.return_value.detect.assert_called_with(self.camera.read_frame.return_value)
        self.draw.assert_called_with(
            self.camera.read_frame.return_value, self.detector.return_value.detect.return_value
        )
        self.status.assert_called_with(self.draw.return_value, 0, "Low", fps=ANY)
        self.show.assert_called_with(app.WINDOW_NAME, self.status.return_value)
        self.assert_cleaned_up()

    def test_counts_and_classifies_each_frame_without_accumulating(self):
        self.wait.side_effect = [-1, -1, ord("q")]
        person = Mock()
        self.detector.return_value.detect.side_effect = [[person] * 5, [person] * 15, []]
        app.run_preview()
        self.assertEqual(
            [call.args[1:] for call in self.status.call_args_list],
            [(5, "Moderate"), (15, "High"), (0, "Low")],
        )

    def test_cli_custom_crowd_thresholds(self):
        self.detector.return_value.detect.return_value = [Mock()] * 3
        with patch("builtins.print"):
            self.assertEqual(app.main([
                "--moderate-threshold", "2", "--high-threshold", "3",
            ]), 0)
        self.status.assert_called_once_with(self.draw.return_value, 3, "High", fps=ANY)
        self.assert_cleaned_up()

    def test_invalid_crowd_thresholds_do_not_load_model_or_open_camera(self):
        for moderate, high in (("0", "5"), ("-1", "5"), ("5", "5"), ("6", "5"), ("1.5", "5")):
            with self.subTest(moderate=moderate, high=high), patch("sys.stderr"):
                with self.assertRaises(SystemExit) as result:
                    app.main(["--moderate-threshold", moderate, "--high-threshold", high])
                self.assertEqual(result.exception.code, 2)
        self.detector.assert_not_called()
        self.handler.assert_not_called()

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

    def test_detection_error_cleans_up(self):
        self.detector.return_value.detect.side_effect = RuntimeError("inference failed")
        with self.assertRaisesRegex(RuntimeError, "inference failed"):
            app.run_preview()
        self.assert_cleaned_up()

    def test_model_load_error_does_not_open_camera(self):
        self.detector.side_effect = RuntimeError("model unavailable")
        with self.assertRaisesRegex(RuntimeError, "model unavailable"):
            app.run_preview()
        self.handler.assert_not_called()
        self.destroy.assert_called_once()

    def test_cli_passes_confidence(self):
        with patch("builtins.print"):
            self.assertEqual(app.main(["--confidence", "0.75"]), 0)
        self.detector.assert_called_once_with(
            confidence=0.75, model_path="yolo11n.pt", device="auto", image_size=640, iou=0.45,
        )
        self.assert_cleaned_up()

    def test_cli_passes_gpu_detection_and_usb_capture_options(self):
        with patch("builtins.print"):
            self.assertEqual(app.main([
                "--camera", "1", "--camera-backend", "dshow",
                "--width", "1920", "--height", "1080", "--fps", "60",
                "--device", "0", "--imgsz", "960", "--iou", "0.6", "--model", "custom.pt",
            ]), 0)
        self.handler.assert_called_once_with(1, width=1920, height=1080, fps=60, backend="dshow")
        self.detector.assert_called_once_with(
            confidence=0.5, model_path="custom.pt", device="cuda:0", image_size=960, iou=0.6,
        )
        self.assert_cleaned_up()

    def test_cli_yolo26_preserves_requested_detection_settings(self):
        with patch("builtins.print"):
            self.assertEqual(app.main([
                "--model", "yolo26n.pt", "--device", "cpu",
                "--confidence", "0.6", "--imgsz", "960",
            ]), 0)
        self.detector.assert_called_once_with(
            confidence=0.6, model_path="yolo26n.pt", device="cpu", image_size=960, iou=0.45,
        )
        self.assert_cleaned_up()

    def test_zoned_yolo26_video_uses_effective_confidence_at_initialization(self):
        self.camera.read_frame.return_value = np.zeros((100, 100, 3), dtype=np.uint8)
        zones = [{"box": [0, 0, 1, 1]}]
        with patch("app.load_zones", return_value=zones), patch("app.VideoFileSource") as video:
            video.return_value.__enter__.return_value = self.camera
            app.run_preview(video="clip.mp4", model_path="yolo26n.pt")
        self.detector.assert_called_once_with(
            confidence=app.ZONE_CONFIDENCE, model_path="yolo26n.pt", device="auto", image_size=640, iou=0.45,
        )
        self.handler.assert_not_called()
        video.return_value.__exit__.assert_called_once()

    def test_zoned_video_preserves_explicit_confidence(self):
        self.camera.read_frame.return_value = np.zeros((100, 100, 3), dtype=np.uint8)
        zones = [{"box": [0, 0, 1, 1]}]
        with patch("app.load_zones", return_value=zones), patch("app.VideoFileSource") as video:
            video.return_value.__enter__.return_value = self.camera
            app.run_preview(video="clip.mp4", model_path="yolo26n.pt", confidence=0.6)
        self.detector.assert_called_once_with(
            confidence=0.6, model_path="yolo26n.pt", device="auto", image_size=640, iou=0.45,
        )

    def test_demo2_wrappers_preserve_detection_options(self):
        for model_path in ("yolo11n.pt", "yolo11s.pt", "yolo26n.pt", "yolo26s.pt", "custom.pt"):
            options = dict(model_path=model_path, device="cpu", image_size=960, iou=0.6)
            for zones in (None, [{"box": [0, 0, 1, 1]}]):
                with self.subTest(model_path=model_path, zones=zones), patch("app.load_zones", return_value=zones):
                    self.detector.reset_mock()
                    wrapped, actual_zones = app.make_detector(0.25, "clip.mp4", **options)
                    self.detector.assert_called_once_with(
                        confidence=app.ZONE_CONFIDENCE if zones else 0.25, **options,
                    )
                    self.assertIs(wrapped.detector, self.detector.return_value)
                    self.assertEqual(actual_zones, zones)

    def test_blank_model_fails_before_starting_backend_or_camera(self):
        with patch("app.start_backend_in_background") as backend:
            for value in ("", "  "):
                with self.subTest(value=value), patch("sys.stderr"), self.assertRaises(SystemExit) as result:
                    app.main(["--serve", "--model", value])
                self.assertEqual(result.exception.code, 2)
        backend.assert_not_called()
        self.detector.assert_not_called()
        self.handler.assert_not_called()

    def test_invalid_device_detection_and_capture_options_fail_before_loading(self):
        for options in (
            ["--device", "gpu"], ["--device", "cuda:-1"], ["--camera", "-1"],
            ["--imgsz", "0"], ["--width", "0"], ["--height", "-1"], ["--fps", "0"],
            ["--iou", "nan"], ["--iou", "inf"], ["--iou", "1.1"],
            ["--camera-backend", "unknown"],
        ):
            with self.subTest(options=options), patch("sys.stderr"), self.assertRaises(SystemExit) as result:
                app.main(options)
            self.assertEqual(result.exception.code, 2)
        self.detector.assert_not_called()
        self.handler.assert_not_called()

    def test_cli_rejects_invalid_confidence_before_loading(self):
        for value in ("-0.1", "1.1", "nan", "inf"):
            with self.subTest(value=value), patch("sys.stderr"):
                with self.assertRaises(SystemExit) as exit_result:
                    app.main(["--confidence", value])
                self.assertEqual(exit_result.exception.code, 2)
        self.detector.assert_not_called()
        self.handler.assert_not_called()

    def test_failed_start_cleans_up_windows(self):
        self.handler.return_value.__enter__.side_effect = RuntimeError("unavailable")
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            app.run_preview()
        self.destroy.assert_called_once()

    def test_window_start_error_releases_camera_and_windows(self):
        self.named_window.side_effect = cv2.error("window unavailable")
        with self.assertRaises(cv2.error):
            app.run_preview()
        self.assert_cleaned_up()

    def test_main_reports_camera_error_and_nonzero_status(self):
        self.camera.read_frame.side_effect = RuntimeError("disconnected")
        with patch("sys.stderr") as stderr, patch("builtins.print") as output:
            self.assertEqual(app.main(["--camera", "2"]), 1)
        self.handler.assert_called_once_with(2, width=1280, height=720, fps=30, backend=app.CAMERA_BACKEND)
        output.assert_any_call("Application error: disconnected", file=stderr)
        self.assert_cleaned_up()


if __name__ == "__main__":
    unittest.main()
