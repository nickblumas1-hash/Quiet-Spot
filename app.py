"""Run local YOLO11n webcam person detection with ``python app.py``."""

import argparse
import sys

import cv2

from camera.cameraHandler import CameraHandler
from config.settings import (
    CONFIDENCE_THRESHOLD,
    CROWD_HIGH_THRESHOLD,
    CROWD_MODERATE_THRESHOLD,
)
from detection.classifier import CrowdClassifier
from detection.counter import PeopleCounter
from detection.detector import PersonDetector
from ui.dashboard import Dashboard


WINDOW_NAME = "Xcelerate - Dashboard (Q or Esc to quit)"


def run_preview(
    camera_index: int = 0,
    confidence: float = CONFIDENCE_THRESHOLD,
    moderate_threshold: int = CROWD_MODERATE_THRESHOLD,
    high_threshold: int = CROWD_HIGH_THRESHOLD,
):
    """Detect, count, and classify each frame, releasing resources on every exit."""
    dashboard = Dashboard(WINDOW_NAME)
    try:
        # Reuse these objects across frames so model weights load only once.
        classifier = CrowdClassifier(moderate_threshold, high_threshold)
        counter = PeopleCounter()
        detector = PersonDetector(confidence=confidence)
        # The context manager releases the webcam on normal exits and errors.
        with CameraHandler(camera_index) as camera:
            dashboard.start()
            while True:
                frame = camera.read_frame()
                # Count only the people that pass the detector's confidence filter.
                people = detector.detect(frame)
                count = counter.count(people)
                crowd_level = classifier.classify(count)
                if not dashboard.show(frame, people, count, crowd_level):
                    break
    finally:
        # Close preview windows even if model loading or frame processing fails.
        dashboard.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Detect people in live webcam footage with YOLO11n.")
    parser.add_argument(
        "--camera", type=int, default=0,
        help="Camera index (default: 0, the default webcam).",
    )
    parser.add_argument(
        "--confidence", type=float, default=CONFIDENCE_THRESHOLD,
        help="Minimum person confidence from 0 to 1 (default: 0.5).",
    )
    parser.add_argument(
        "--moderate-threshold", type=int, default=CROWD_MODERATE_THRESHOLD,
        help=f"Minimum count for Moderate crowd (default: {CROWD_MODERATE_THRESHOLD}).",
    )
    parser.add_argument(
        "--high-threshold", type=int, default=CROWD_HIGH_THRESHOLD,
        help=f"Minimum count for High crowd (default: {CROWD_HIGH_THRESHOLD}).",
    )
    args = parser.parse_args(argv)
    # Reject invalid options before loading weights or opening the webcam.
    if not 0 <= args.confidence <= 1:
        parser.error("--confidence must be between 0 and 1")
    if not 0 < args.moderate_threshold < args.high_threshold:
        parser.error("crowd thresholds must satisfy 0 < --moderate-threshold < --high-threshold")
    try:
        print("Loading YOLO11n and starting webcam. Press Q or Esc, or close the window to stop.")
        run_preview(args.camera, args.confidence, args.moderate_threshold, args.high_threshold)
    except KeyboardInterrupt:
        print("\nWebcam stopped.")
    except (RuntimeError, cv2.error) as error:
        print(f"Application error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
