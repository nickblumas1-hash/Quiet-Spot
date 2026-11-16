"""Defaults for local person detection and crowd classification."""

MODEL_PATH = "yolo11n.pt"
CONFIDENCE_THRESHOLD = 0.5
PERSON_CLASS_ID = 0  # Person in the pretrained COCO class list.

# Inclusive person-count lower bounds; require 0 < moderate < high.
CROWD_MODERATE_THRESHOLD = 5
CROWD_HIGH_THRESHOLD = 15
