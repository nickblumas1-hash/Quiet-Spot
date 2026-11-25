"""Own the webcam connection and expose frames to the application."""

import cv2

from config.settings import CAMERA_BACKEND, CAMERA_FPS, CAMERA_HEIGHT, CAMERA_INDEX, CAMERA_WIDTH


CAMERA_BACKENDS = {
    "auto": cv2.CAP_ANY,
    "dshow": cv2.CAP_DSHOW,
    "msmf": cv2.CAP_MSMF,
    "v4l2": cv2.CAP_V4L2,
}


class CameraHandler:
    """Read from the default webcam (index 0) or another camera index.

    Use as a context manager to release the camera even when processing fails.
    Calling ``start()`` and ``release()`` more than once is safe.
    """

    def __init__(self, camera_index: int = CAMERA_INDEX, *, width: int = CAMERA_WIDTH,
                 height: int = CAMERA_HEIGHT, fps: int = CAMERA_FPS,
                 backend: str = CAMERA_BACKEND):
        if not isinstance(camera_index, int) or camera_index < 0:
            raise ValueError("Camera index must be a non-negative integer.")
        if any(not isinstance(value, int) or value <= 0 for value in (width, height, fps)):
            raise ValueError("Camera width, height, and FPS must be positive integers.")
        if backend not in CAMERA_BACKENDS:
            raise ValueError(f"Camera backend must be one of: {', '.join(CAMERA_BACKENDS)}.")
        self.camera_index = camera_index
        self.width, self.height, self.fps, self.backend = width, height, fps, backend
        self._capture = None

    def start(self):
        """Open the camera, raising an actionable error if unavailable."""
        # Repeated start calls reuse the open connection.
        if self._capture is not None:
            return self

        self._capture = (
            cv2.VideoCapture(self.camera_index) if self.backend == "auto"
            else cv2.VideoCapture(self.camera_index, CAMERA_BACKENDS[self.backend])
        )
        try:
            if not self._capture.isOpened():
                raise RuntimeError(
                    f"Cannot open camera {self.camera_index}. Check that it is "
                    "connected, camera access is allowed, and no other app is using it."
                )
            # Request HD capture. Unsupported settings can return False; keep
            # using the camera's available resolution in that case.
            self._capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self._capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self._capture.set(cv2.CAP_PROP_FPS, self.fps)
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
