"""Run the local webcam preview with ``python app.py``."""

import argparse
import sys

import cv2

from camera.cameraHandler import CameraHandler


WINDOW_NAME = "Xcelerate - Live webcam (Q or Esc to quit)"


def run_preview(camera_index: int = 0):
    """Display continuous footage and always release camera and window resources."""
    try:
        with CameraHandler(camera_index) as camera:
            cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
            while True:
                frame = camera.read_frame()
                cv2.imshow(WINDOW_NAME, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q"), 27):
                    break
                if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    break
    finally:
        cv2.destroyAllWindows()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Display live webcam footage.")
    parser.add_argument(
        "--camera", type=int, default=0,
        help="Camera index (default: 0, the default webcam).",
    )
    args = parser.parse_args(argv)
    try:
        print("Starting webcam. Press Q or Esc, or close the preview window to stop.")
        run_preview(args.camera)
    except KeyboardInterrupt:
        print("\nWebcam stopped.")
    except (RuntimeError, cv2.error) as error:
        print(f"Webcam error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
