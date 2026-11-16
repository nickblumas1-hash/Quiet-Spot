"""Defaults for local person detection and crowd classification."""

MODEL_PATH = "yolo11n.pt"
CONFIDENCE_THRESHOLD = 0.5
PERSON_CLASS_ID = 0  # Person in the pretrained COCO class list.

# Requested webcam resolution; cameras may select the nearest supported mode.
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# Inclusive person-count lower bounds; require 0 < moderate < high.
CROWD_MODERATE_THRESHOLD = 5
CROWD_HIGH_THRESHOLD = 15
