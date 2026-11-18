"""Share YOLO's latest annotated frame and stats with the backend's admin stream.

The camera loop and the web server run in the same process when app.py is
started with --serve. The loop writes here; the backend's /api/stream and
/api/camera endpoints read from here. Frames never leave this machine.
"""

import threading
import time


class FrameBuffer:
    """Thread-safe holder for the newest JPEG frame and its detection stats."""

    def __init__(self):
        self._condition = threading.Condition()
        self._jpeg = None
        self._stats = {}
        self._seq = 0
        self._updated_at = None

    def publish(self, jpeg: bytes, stats: dict):
        """Store a new frame and wake every stream waiting for one."""
        with self._condition:
            self._jpeg = jpeg
            self._stats = dict(stats)
            self._seq += 1
            self._updated_at = time.monotonic()
            self._condition.notify_all()

    def wait_for_frame(self, after_seq: int, timeout: float = 2.0):
        """Return (seq, jpeg) for the first frame newer than after_seq, or None on timeout."""
        with self._condition:
            if not self._condition.wait_for(lambda: self._seq > after_seq, timeout=timeout):
                return None
            return self._seq, self._jpeg

    def is_active(self, max_age: float = 5.0) -> bool:
        """True while the camera loop has produced a frame recently."""
        with self._condition:
            return self._updated_at is not None and time.monotonic() - self._updated_at <= max_age

    def snapshot(self) -> dict:
        """Latest stats plus whether the camera is currently live."""
        with self._condition:
            stats = dict(self._stats)
        stats["active"] = self.is_active()
        return stats


# One buffer per camera feed: app.py writes them, backend/main.py reads them.
# Feed "1" is the main camera (webcam or --video); feed "2" is the --demo2 clip.
feeds = {"1": FrameBuffer(), "2": FrameBuffer()}
latest = feeds["1"]  # kept for older callers


def for_feed(name: str) -> FrameBuffer | None:
    return feeds.get(str(name))
