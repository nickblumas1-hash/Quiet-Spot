"""Check filtering and drawing without downloading model weights."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from detection.detector import PersonDetection, PersonDetector
from utils.visualization import draw_crowd_status, draw_detections


def result_with_boxes(rows):
    data = np.array(rows, dtype=float).reshape(-1, 6)
    boxes = Mock()
    boxes.cpu.return_value = SimpleNamespace(
        xyxy=data[:, :4], conf=data[:, 4], cls=data[:, 5]
    )
    return SimpleNamespace(boxes=boxes)


class DetectorTests(unittest.TestCase):
    def setUp(self):
        self.loader = patch("detection.detector.load_model").start()
        self.addCleanup(patch.stopall)
        self.model = self.loader.return_value
        self.frame = np.zeros((100, 100, 3), dtype=np.uint8)

    def test_loads_pretrained_weights_once_for_multiple_frames(self):
        self.model.predict.return_value = [result_with_boxes([])]
        detector = PersonDetector()
        detector.detect(self.frame)
        detector.detect(self.frame)
        self.loader.assert_called_once_with("yolo11n.pt")
        self.assertEqual(self.model.predict.call_count, 2)

    def test_filters_people_by_class_and_confidence(self):
        self.model.predict.return_value = [result_with_boxes([
            [10.2, 20.8, 50.1, 90.4, 0.9, 0],
            [1, 2, 30, 40, 0.49, 0],
            [5, 6, 40, 50, 0.99, 2],
            [15, 25, 55, 95, 0.5, 0],
        ])]
        people = PersonDetector(confidence=0.5).detect(self.frame)
        self.assertEqual(people, [
            PersonDetection((10, 21, 50, 90), 0.9),
            PersonDetection((15, 25, 55, 95), 0.5),
        ])
        self.model.predict.assert_called_once_with(
            source=self.frame, classes=[0], conf=0.5, iou=0.45, verbose=False
        )

    def test_custom_threshold(self):
        self.model.predict.return_value = [result_with_boxes([
            [10, 20, 50, 90, 0.7, 0],
            [15, 25, 55, 95, 0.95, 0],
        ])]
        people = PersonDetector(confidence=0.8).detect(self.frame)
        self.assertEqual(len(people), 1)
        self.assertEqual(people[0].confidence, 0.95)
        self.assertEqual(self.model.predict.call_args.kwargs["conf"], 0.8)

    def test_no_detections(self):
        for results in ([], [result_with_boxes([])], [SimpleNamespace(boxes=None)]):
            with self.subTest(results=results):
                self.model.predict.return_value = results
                self.assertEqual(PersonDetector().detect(self.frame), [])

    def test_invalid_confidence_does_not_load_weights(self):
        for confidence in (-0.1, 1.1, float("nan"), float("inf")):
            with self.subTest(confidence=confidence):
                with self.assertRaisesRegex(ValueError, "between 0 and 1"):
                    PersonDetector(confidence=confidence)
        self.loader.assert_not_called()

    def test_load_failure_explains_weights_download(self):
        self.loader.side_effect = OSError("offline")
        with self.assertRaisesRegex(RuntimeError, "first-run weights download"):
            PersonDetector()

    def test_windows_policy_block_reports_runtime_remediation(self):
        blocked_error = OSError("An Application Control policy has blocked c10.dll")
        blocked_error.winerror = 4551
        self.loader.side_effect = blocked_error
        with self.assertRaises(RuntimeError) as result:
            PersonDetector()
        message = str(result.exception)
        self.assertIn("Windows Application Control", message)
        self.assertIn("CodeIntegrity/Operational", message)
        self.assertIn('python -c "import torch"', message)
        self.assertNotIn("first-run weights download", message)
        self.assertIs(result.exception.__cause__, blocked_error)

    def test_inference_failure_is_reported(self):
        self.model.predict.side_effect = ValueError("invalid input")
        with self.assertRaisesRegex(RuntimeError, "YOLO person detection failed"):
            PersonDetector().detect(self.frame)


class VisualizationTests(unittest.TestCase):
    def test_draws_current_count_and_crowd_without_modifying_source(self):
        frame = np.zeros((100, 400, 3), dtype=np.uint8)
        with patch("utils.visualization.cv2.putText") as text:
            annotated = draw_crowd_status(frame, 5, "Moderate")
        self.assertEqual(text.call_args.args[1], "People: 5 | Crowd: Moderate")
        self.assertIsNot(annotated, frame)
        np.testing.assert_array_equal(frame, np.zeros_like(frame))

    def test_draws_box_and_preserves_source_frame(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        with patch("utils.visualization.cv2.putText") as text:
            annotated = draw_detections(frame, [PersonDetection((10, 30, 60, 90), 0.85)])
        np.testing.assert_array_equal(annotated[30, 10], [0, 0, 255])
        self.assertEqual(text.call_args.args[1], "Person 85%")
        self.assertFalse(frame.any())

    def test_empty_detections_preserve_image(self):
        frame = np.zeros((100, 100, 3), dtype=np.uint8)
        np.testing.assert_array_equal(draw_detections(frame, []), frame)


if __name__ == "__main__":
    unittest.main()
