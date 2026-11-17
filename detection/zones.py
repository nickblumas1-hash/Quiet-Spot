"""Count people only inside a camera's study zones.

A fixed camera usually sees more than the study space: glass, reflections,
other floors. Real people-counting systems draw "counting zones" once per
camera and ignore everything else. This does the same: each zone is cut out
of the full-resolution frame and given to YOLO on its own, so the people in it
look bigger to the model (YOLO shrinks whatever it is given to 640 px).

Zones are fractions of the frame (0-1), so they work at any resolution, and
live in a small JSON file next to the video, e.g. demo_videos/library.zones.json:
    {"zones": [{"name": "Left", "box": [0.0, 0.648, 0.1875, 0.944]}, ...]}
"""

import json
from pathlib import Path

from detection.dedupe import suppress_nested
from detection.detector import PersonDetection


def load_zones(video_path: str):
    """Zones for a clip from <name>.zones.json beside it, or None if there isn't one."""
    path = Path(video_path).with_suffix(".zones.json")
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    zones = []
    for zone in data.get("zones", []):
        x0, y0, x1, y1 = (float(v) for v in zone["box"])
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError(f"Zone {zone.get('name', '?')} in {path.name} must be fractions from 0 to 1.")
        zones.append({"name": zone.get("name", f"Zone {len(zones) + 1}"), "box": (x0, y0, x1, y1)})
    return zones or None


def zone_pixels(zone, width: int, height: int):
    x0, y0, x1, y1 = zone["box"]
    return round(x0 * width), round(y0 * height), round(x1 * width), round(y1 * height)


class ZoneDetector:
    """Wraps a PersonDetector; same detect(frame) -> list[PersonDetection] interface."""

    def __init__(self, detector, zones):
        if not zones:
            raise ValueError("ZoneDetector needs at least one zone.")
        self.detector = detector
        self.zones = zones

    def detect(self, frame) -> list[PersonDetection]:
        height, width = frame.shape[:2]
        people = []
        for zone in self.zones:
            x0, y0, x1, y1 = zone_pixels(zone, width, height)
            found = self.detector.detect(frame[y0:y1, x0:x1])
            for person in suppress_nested(found):
                bx1, by1, bx2, by2 = person.bbox
                people.append(PersonDetection((bx1 + x0, by1 + y0, bx2 + x0, by2 + y0), person.confidence))
        return people
