"""The recorded-clip source loops and behaves like the webcam handler."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

import app
from camera.video_source import VideoFileSource


def write_clip(path, frames=5, fps=50):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    for i in range(frames):
        writer.write(np.full((48, 64, 3), i * 40, dtype=np.uint8))
    writer.release()


class VideoFileSourceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clip = Path(self.dir.name) / "clip.avi"
        write_clip(self.clip)

    def test_reads_frames_and_loops_past_the_end(self):
        with VideoFileSource(self.clip) as video:
            frames = [video.read_frame() for _ in range(12)]  # more than the 5 in the clip
        self.assertTrue(all(f.shape == (48, 64, 3) for f in frames))

    def test_slow_motion_paces_frames_further_apart(self):
        import time
        with VideoFileSource(self.clip, speed=0.25) as video:  # 50 fps clip -> 12.5 fps
            video.read_frame()
            start = time.monotonic()
            for _ in range(3):
                video.read_frame()
            self.assertGreaterEqual(time.monotonic() - start, 3 * 0.08 * 0.9)

    def test_speed_must_be_sensible(self):
        with self.assertRaises(ValueError):
            VideoFileSource(self.clip, speed=0)

    def test_missing_file_has_a_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "Cannot find the video"):
            VideoFileSource(Path(self.dir.name) / "nope.mp4").start()

    def test_release_is_safe_twice(self):
        video = VideoFileSource(self.clip).start()
        video.release()
        video.release()

    def test_cli_rejects_a_missing_video_before_loading_anything(self):
        with patch("app.PersonDetector") as detector, patch("sys.stderr"):
            with self.assertRaises(SystemExit):
                app.main(["--video", str(Path(self.dir.name) / "missing.mp4")])
        detector.assert_not_called()

    def test_run_preview_uses_the_clip_instead_of_the_webcam(self):
        with patch("app.PersonDetector") as detector, patch("app.CameraHandler") as webcam:
            detector.return_value.detect.return_value = []
            with patch("ui.dashboard.cv2.namedWindow"), patch("ui.dashboard.cv2.imshow"), \
                    patch("ui.dashboard.cv2.waitKey", return_value=ord("q")), \
                    patch("ui.dashboard.cv2.getWindowProperty", return_value=1), \
                    patch("ui.dashboard.cv2.destroyAllWindows"):
                app.run_preview(video=str(self.clip))
        webcam.assert_not_called()
        detector.return_value.detect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
