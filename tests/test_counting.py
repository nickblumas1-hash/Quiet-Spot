"""Check per-frame counting and configurable crowd boundaries without a model."""

import unittest

from detection.classifier import CrowdClassifier
from detection.counter import PeopleCounter
from detection.detector import PersonDetection


class PeopleCounterTests(unittest.TestCase):
    def test_empty_single_multiple_and_subsequent_empty_frames(self):
        counter = PeopleCounter()
        person = PersonDetection((1, 2, 3, 4), 0.9)
        for detections, expected in (([], 0), ([person], 1), ([person] * 12, 12), ([], 0)):
            with self.subTest(expected=expected):
                self.assertEqual(counter.count(detections), expected)


class CrowdClassifierTests(unittest.TestCase):
    def test_default_boundaries(self):
        classifier = CrowdClassifier()
        for count, expected in (
            (0, "Low"), (4, "Low"), (5, "Moderate"), (6, "Moderate"),
            (14, "Moderate"), (15, "High"), (16, "High"), (1000, "High"),
        ):
            with self.subTest(count=count):
                self.assertEqual(classifier.classify(count), expected)

    def test_custom_boundaries_and_independent_instances(self):
        classifier = CrowdClassifier(moderate_threshold=1, high_threshold=3)
        self.assertEqual(
            [classifier.classify(count) for count in range(5)],
            ["Low", "Moderate", "Moderate", "High", "High"],
        )
        self.assertEqual(CrowdClassifier().classify(3), "Low")

    def test_rejects_invalid_thresholds(self):
        for moderate, high in (
            (0, 15), (-1, 15), (5, 5), (15, 5), (5, 0),
            (1.5, 15), (5, 15.5), (True, 15), (5, False),
            ("5", 15), (5, None), (5, float("inf")), (float("nan"), 15),
        ):
            with self.subTest(moderate=moderate, high=high):
                with self.assertRaisesRegex(ValueError, "0 < moderate < high"):
                    CrowdClassifier(moderate, high)

    def test_rejects_invalid_counts(self):
        classifier = CrowdClassifier()
        for count in (-1, 1.5, True, None, "5", float("nan"), float("inf")):
            with self.subTest(count=count):
                with self.assertRaisesRegex(ValueError, "non-negative integer"):
                    classifier.classify(count)


if __name__ == "__main__":
    unittest.main()
