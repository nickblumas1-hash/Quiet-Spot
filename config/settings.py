"""Defaults for local person detection and crowd classification."""

MODEL_PATH = "yolo11n.pt"  # Local weights, downloaded by Ultralytics if missing.
CONFIDENCE_THRESHOLD = 0.5  # Minimum model confidence required to count a person.
PERSON_CLASS_ID = 0  # Person in the pretrained COCO class list.

# Requested webcam resolution; cameras may select the nearest supported mode.
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# Inclusive person-count lower bounds; require 0 < moderate < high.
# Defaults: Low = 0-4, Moderate = 5-14, High = 15+ people in the current frame.
CROWD_MODERATE_THRESHOLD = 5
CROWD_HIGH_THRESHOLD = 15
