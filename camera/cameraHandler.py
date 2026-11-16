"""Own the webcam connection and expose frames to the application."""

import cv2

from config.settings import CAMERA_HEIGHT, CAMERA_WIDTH


class CameraHandler:
    """Read from the default webcam (index 0) or another camera index.

    Use as a context manager to release the camera even when processing fails.
    Calling ``start()`` and ``release()`` more than once is safe.
    """

    def __init__(self, camera_index: int = 0):
        self.camera_index = camera_index
        self._capture = None

    def start(self):
        """Open the camera, raising an actionable error if unavailable."""
        # Repeated start calls reuse the open connection.
        if self._capture is not None:
            return self

        self._capture = cv2.VideoCapture(self.camera_index)
        try:
            if not self._capture.isOpened():
                raise RuntimeError(
                    f"Cannot open camera {self.camera_index}. Check that it is "
                    "connected, camera access is allowed, and no other app is using it."
                )
            # Request HD capture. Unsupported settings can return False; keep
            # using the camera's available resolution in that case.
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        except BaseException:
            # Startup must release its capture even if interrupted with Ctrl+C.
            self.release()
            raise
        return self

    def read_frame(self):
        """Return the next BGR frame, or raise if the camera stops supplying video."""
        if self._capture is None:
            raise RuntimeError("Camera is not started. Call start() before reading frames.")

        success, frame = self._capture.read()
        # Some camera backends report success but still return an empty image.
        if not success or frame is None or frame.size == 0:
            raise RuntimeError(
                f"Cannot read a frame from camera {self.camera_index}. "
                "Check the connection and restart the preview."
            )
        return frame

    def release(self):
        """Release the webcam; safe to call after failed startup or repeated cleanup."""
        capture = self._capture
        # Clear ownership first so subsequent release calls are harmless.
        self._capture = None
        if capture is not None:
            capture.release()

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
