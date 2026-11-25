"""Defaults for local person detection and crowd classification."""

import sys

# Keep YOLO11n as the baseline until campus benchmarks justify a new default.
# --model also supports yolo11s.pt, yolo26n.pt, yolo26s.pt and custom weights.
MODEL_PATH = "yolo11n.pt"  # Official weights download on first use if missing.
DEVICE = "auto"  # First CUDA GPU when available; otherwise CPU. Also accepts cpu/cuda:N.
IMAGE_SIZE = 640  # YOLO inference size; larger values can find smaller people but cost more.
CONFIDENCE_THRESHOLD = 0.5  # Minimum model confidence required to count a person.
PERSON_CLASS_ID = 0  # Person in the pretrained COCO class list.
# Duplicate boxes: NMS-based models merge boxes above IOU_THRESHOLD (their default
# 0.7 left "half person + whole person" pairs); a box at least NESTED_OVERLAP inside a
# more confident box is also treated as the same person (detection/dedupe.py).
# YOLO26 end-to-end inference may bypass NMS; application deduplication still applies.
IOU_THRESHOLD = 0.45
NESTED_OVERLAP = 0.8

# Requested webcam resolution; cameras may select the nearest supported mode.
CAMERA_INDEX = 0  # USB cameras can also be index 0; indexes depend on the backend.
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FPS = 30
# Use the working DirectShow capture path on Windows. Override with --camera-backend.
CAMERA_BACKEND = "dshow" if sys.platform == "win32" else "auto"

# Inclusive person-count lower bounds; require 0 < moderate < high.
# Defaults: Low = 0-4, Moderate = 5-14, High = 15+ people in the current frame.
CROWD_MODERATE_THRESHOLD = 5
CROWD_HIGH_THRESHOLD = 15

# Publishing live counts to the Quiet Spot backend (see BACKEND.md).
API_URL = "http://localhost:8000"  # Where `uvicorn backend.main:app` listens.
PUBLISH_INTERVAL_S = 3.0  # Seconds between counts sent to the backend.
SMOOTHING_WINDOW = 31  # Frames in the rolling median (~1-2 s of video) that steadies the count.
