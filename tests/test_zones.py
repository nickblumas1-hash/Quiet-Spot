"""Counting zones: only people inside a camera's study areas are counted."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from detection.detector import PersonDetection
from detection.zones import ZoneDetector, load_zones


class FakeDetector:
    """Finds one person in the middle of whatever image it is given."""
    def __init__(self):
        self.shapes = []

    def detect(self, frame):
        self.shapes.append(frame.shape[:2])
        h, w = frame.shape[:2]
        return [PersonDetection((w // 4, h // 4, 3 * w // 4, 3 * h // 4), 0.9)]


class ZoneTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.video = Path(self.dir.name) / "clip.mp4"

    def write_zones(self, zones):
        self.video.with_suffix(".zones.json").write_text(json.dumps({"zones": zones}))

    def test_no_zone_file_means_no_zones(self):
        self.assertIsNone(load_zones(self.video))

    def test_each_zone_is_cropped_and_boxes_map_back_to_the_frame(self):
        self.write_zones([{"name": "A", "box": [0, 0, 0.5, 0.5]}, {"name": "B", "box": [0.5, 0.5, 1, 1]}])
        fake = FakeDetector()
        people = ZoneDetector(fake, load_zones(self.video)).detect(np.zeros((100, 200, 3), np.uint8))
        self.assertEqual(fake.shapes, [(50, 100), (50, 100)])
        self.assertEqual([p.bbox for p in people], [(25, 12, 75, 37), (125, 62, 175, 87)])

    def test_bad_zone_is_rejected(self):
        self.write_zones([{"name": "Oops", "box": [0.5, 0, 0.2, 1]}])
        with self.assertRaises(ValueError):
            load_zones(self.video)

    def test_the_library_clip_ships_with_zones(self):
        zones = load_zones(Path(__file__).resolve().parent.parent / "demo_videos" / "library.mp4")
        if zones is None:
            self.skipTest("demo_videos/library.zones.json not present")
        self.assertEqual(len(zones), 3)


if __name__ == "__main__":
    unittest.main()
