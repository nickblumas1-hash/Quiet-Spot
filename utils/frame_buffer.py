"""Share YOLO's latest video frames and stats with the backend's admin stream.

The camera loop and the web server run in the same process when app.py is
started with --serve. The loop writes here; the backend's /api/stream and
/api/camera endpoints read from here. Frames never leave this machine.
"""

import threading
import time

from utils.publisher import CountPublisher, PublisherGroup


class FrameBuffer:
    """Thread-safe holder for the newest JPEG frame and its detection stats."""

    def __init__(self):
        self._condition = threading.Condition()
        self._jpeg = None
        self._original_jpeg = None
        self._stats = {}
        self._seq = 0
        self._updated_at = None
        self._publisher = None

    def attach_publisher(self, publisher: CountPublisher | PublisherGroup | None):
        with self._condition:
            self._publisher = publisher

    def set_area(self, area_id: str | None) -> bool:
        with self._condition:
            if self._publisher is None:
                return False
            self._publisher.set_area(area_id)
            return True

    def publish(self, jpeg: bytes, stats: dict, *, original_jpeg: bytes | None = None):
        """Store a new frame and wake every stream waiting for one."""
        with self._condition:
            self._jpeg = jpeg
            self._original_jpeg = original_jpeg
            self._stats = dict(stats)
            self._seq += 1
            self._updated_at = time.monotonic()
            self._condition.notify_all()

    def wait_for_frame(self, after_seq: int, timeout: float = 2.0, *, original: bool = False):
        """Return (seq, jpeg) for the first frame newer than after_seq, or None on timeout."""
        with self._condition:
            def ready():
                return self._seq > after_seq and (not original or self._original_jpeg is not None)

            if not self._condition.wait_for(ready, timeout=timeout):
                return None
            return self._seq, self._original_jpeg if original else self._jpeg

    def is_active(self, max_age: float = 5.0) -> bool:
        """True while the camera loop has produced a frame recently."""
        with self._condition:
            return self._updated_at is not None and time.monotonic() - self._updated_at <= max_age

    def snapshot(self) -> dict:
        """Latest stats plus whether the camera is currently live."""
        with self._condition:
            stats = dict(self._stats)
            if self._publisher is not None:
                stats["area_id"] = self._publisher.area_id
                stats["can_change_area"] = True
        stats["active"] = self.is_active()
        return stats


# One buffer per camera feed: app.py writes them, backend/main.py reads them.
# Feed "1" is the main camera (webcam or --video); feed "2" is the --demo2 clip.
feeds = {"1": FrameBuffer(), "2": FrameBuffer()}
latest = feeds["1"]  # kept for older callers


def for_feed(name: str) -> FrameBuffer | None:
    return feeds.get(str(name))
