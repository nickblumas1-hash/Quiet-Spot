"""Play a recorded clip as if it were a webcam (backup for demos).

Same interface as CameraHandler (start / read_frame / release, context manager),
so app.py can swap one for the other. The clip loops forever and is paced to its
own frame rate, so a 30 fps recording plays at real speed instead of racing.
``speed`` slows it down (0.25 = quarter speed) or speeds it up.
"""

import time
from pathlib import Path

import cv2


class VideoFileSource:
    def __init__(self, path: str, loop: bool = True, speed: float = 1.0):
        if not 0 < speed <= 4:
            raise ValueError("speed must be between 0 and 4 (1 = normal, 0.25 = quarter speed)")
        self.path = str(path)
        self.loop = loop
        self.speed = speed
        self._capture = None
        self._frame_interval = 0.0
        self._next_frame_at = 0.0

    def start(self):
        if self._capture is not None:
            return self
        if not Path(self.path).is_file():
            raise RuntimeError(f"Cannot find the video file '{self.path}'. Check the name and folder.")
        self._capture = cv2.VideoCapture(self.path)
        if not self._capture.isOpened():
            self.release()
            raise RuntimeError(
                f"Cannot open the video '{self.path}'. Try an .mp4 file "
                "(iPhone .mov clips usually work too)."
            )
        fps = self._capture.get(cv2.CAP_PROP_FPS) or 0
        # Some files report 0 or a nonsense rate; fall back to 30 fps.
        self._frame_interval = (1 / fps if 1 <= fps <= 120 else 1 / 30) / self.speed
        self._next_frame_at = time.monotonic()
        return self

    def read_frame(self):
        if self._capture is None:
            raise RuntimeError("Video is not started. Call start() before reading frames.")
        # Pace to the clip's frame rate. If detection is slower than the clip,
        # skip ahead so the video still plays at real-world speed.
        now = time.monotonic()
        if now < self._next_frame_at:
            time.sleep(self._next_frame_at - now)
        else:
            behind = int((now - self._next_frame_at) / self._frame_interval)
            for _ in range(behind):
                if not self._capture.grab():
                    break
        self._next_frame_at = max(self._next_frame_at + self._frame_interval, time.monotonic())

        success, frame = self._capture.read()
        if (not success or frame is None or frame.size == 0) and self.loop:
            self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)  # End of clip: start again.
            success, frame = self._capture.read()
        if not success or frame is None or frame.size == 0:
            raise RuntimeError(f"Cannot read a frame from the video '{self.path}'.")
        return frame

    def release(self):
        capture, self._capture = self._capture, None
        if capture is not None:
            capture.release()

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
