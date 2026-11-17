"""OpenCV dashboard for annotated webcam footage and live crowd metrics."""

from collections import deque
from time import perf_counter

import cv2

from utils.visualization import draw_crowd_status, draw_detections


class Dashboard:
    """Own the preview window and measure throughput over the latest 30 frames."""

    def __init__(self, window_name="Xcelerate - Dashboard (Q or Esc to quit)"):
        self.window_name = window_name
        self.fps = 0.0
        self._frame_times = deque(maxlen=30)
        self._last_frame_time = None

    def start(self):
        """Open a resizable window and start timing after model/camera startup."""
        if self._last_frame_time is not None:
            return self
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        self._frame_times.clear()
        self.fps = 0.0
        self._last_frame_time = perf_counter()
        return self

    def show(self, frame, detections, count: int, crowd_level: str) -> bool:
        """Display one annotated frame; return False when the user requests exit."""
        if self._last_frame_time is None:
            raise RuntimeError("Dashboard is not started. Call start() before showing frames.")

        now = perf_counter()
        elapsed = now - self._last_frame_time
        self._last_frame_time = now
        if elapsed > 0:
            self._frame_times.append(elapsed)
            self.fps = len(self._frame_times) / sum(self._frame_times)

        annotated = draw_detections(frame, detections)
        annotated = draw_crowd_status(annotated, count, crowd_level, fps=self.fps)
        cv2.imshow(self.window_name, annotated)
        # waitKey processes window events as well as keyboard input.
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q"), 27):
            return False
        return cv2.getWindowProperty(self.window_name, cv2.WND_PROP_VISIBLE) >= 1

    def close(self):
        """Release preview windows, including after partial startup or errors."""
        self._last_frame_time = None
        self._frame_times.clear()
        self.fps = 0.0
        cv2.destroyAllWindows()
