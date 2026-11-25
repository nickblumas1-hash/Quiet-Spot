"""Check filtering and drawing without downloading model weights."""

from types import SimpleNamespace
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import numpy as np

from detection.detector import PersonDetection, PersonDetector, load_model, normalize_device, select_device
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
        self.device_selector = patch("detection.detector.select_device", return_value="cpu").start()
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

    def test_model_families_share_filtering_and_inference_settings(self):
        self.model.predict.return_value = [result_with_boxes([
            [10, 20, 50, 90, 0.7, 0], [10, 20, 50, 90, 0.9, 2],
        ])]
        for model_path in ("yolo11n.pt", "yolo11s.pt", "yolo26n.pt", "yolo26s.pt"):
            with self.subTest(model_path=model_path):
                self.loader.reset_mock()
                detector = PersonDetector(
                    model_path=model_path, confidence=0.6, device="cpu", image_size=960, iou=0.55,
                )
                self.assertEqual(detector.detect(self.frame), [PersonDetection((10, 20, 50, 90), 0.7)])
                self.loader.assert_called_once_with(model_path)
                self.model.predict.assert_called_with(
                    source=self.frame, classes=[0], conf=0.6, iou=0.55,
                    imgsz=960, device="cpu", verbose=False,
                )

    def test_logs_selected_configuration_and_accepts_path_objects(self):
        with self.assertLogs("detection.detector", level="INFO") as output:
            PersonDetector(
                model_path=Path("weights") / "yolo26n.pt", confidence=0.6,
                device="cpu", image_size=960, iou=0.55,
            )
        message = " ".join(output.output)
        for value in ("yolo26n.pt", "requested_device=cpu", "device=cpu", "confidence=0.6", "imgsz=960", "iou=0.55"):
            self.assertIn(value, message)
        self.loader.assert_called_once_with(str(Path("weights") / "yolo26n.pt"))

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
            source=self.frame, classes=[0], conf=0.5, iou=0.45,
            imgsz=640, device="cpu", verbose=False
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

    def test_custom_settings_reach_gpu_prediction(self):
        self.device_selector.return_value = "cuda:1"
        self.model.predict.return_value = []
        detector = PersonDetector(model_path="custom.pt", device="cuda:1", image_size=960, iou=0.6)
        detector.detect(self.frame)
        self.loader.assert_called_once_with("custom.pt")
        self.device_selector.assert_called_once_with("cuda:1")
        self.assertEqual(self.model.predict.call_args.kwargs["device"], "cuda:1")
        self.assertEqual(self.model.predict.call_args.kwargs["imgsz"], 960)
        self.assertEqual(self.model.predict.call_args.kwargs["iou"], 0.6)

    def test_cuda_failure_reloads_cpu_model_and_stays_on_cpu(self):
        for message in ("CUDA out of memory", "cuDNN error", "CUDA driver initialization failed"):
            with self.subTest(message=message):
                self.device_selector.return_value = "cuda:0"
                gpu, cpu = Mock(), Mock()
                gpu.predict.side_effect = RuntimeError(message)
                cpu.predict.return_value = [result_with_boxes([[1, 2, 30, 40, 0.9, 0]])]
                self.loader.side_effect = [gpu, cpu]
                self.loader.reset_mock()
                detector = PersonDetector()
                with self.assertLogs("detection.detector", level="WARNING"):
                    people = detector.detect(self.frame)
                self.assertEqual(len(people), 1)
                self.assertEqual(detector.detect(self.frame), people)
                self.assertEqual(detector.device, "cpu")
                self.assertEqual(self.loader.call_count, 2)
                gpu.predict.assert_called_once()
                self.assertEqual(cpu.predict.call_count, 2)
                self.assertTrue(all(c.kwargs["device"] == "cpu" for c in cpu.predict.call_args_list))

    def test_non_cuda_gpu_error_does_not_trigger_fallback(self):
        self.device_selector.return_value = "cuda:0"
        self.model.predict.side_effect = ValueError("invalid frame")
        detector = PersonDetector()
        with self.assertRaisesRegex(RuntimeError, "invalid frame"):
            detector.detect(self.frame)
        self.loader.assert_called_once()
        self.assertEqual(detector.device, "cuda:0")

    def test_cpu_failure_is_not_retried(self):
        self.model.predict.side_effect = RuntimeError("out of memory")
        with self.assertRaisesRegex(RuntimeError, "out of memory"):
            PersonDetector().detect(self.frame)
        self.loader.assert_called_once()
        self.model.predict.assert_called_once()

    def test_failed_cpu_retry_is_reported(self):
        self.device_selector.return_value = "cuda:0"
        cpu = Mock()
        self.model.predict.side_effect = RuntimeError("CUDA failure")
        cpu.predict.side_effect = RuntimeError("CPU inference failed")
        self.loader.side_effect = [self.model, cpu]
        detector = PersonDetector()
        with self.assertLogs("detection.detector", level="WARNING"), \
                self.assertRaisesRegex(RuntimeError, "CPU inference failed"):
            detector.detect(self.frame)
        cpu.predict.assert_called_once()

    def test_yolo26_cpu_fallback_keeps_requested_weights_and_configuration(self):
        self.device_selector.return_value = "cuda:0"
        cpu = Mock()
        self.model.predict.side_effect = RuntimeError("CUDA out of memory")
        cpu.predict.return_value = []
        self.loader.side_effect = [self.model, cpu]
        detector = PersonDetector(
            model_path="yolo26s.pt", confidence=0.6, device="cuda", image_size=960, iou=0.55,
        )
        with self.assertLogs("detection.detector", level="WARNING"):
            self.assertEqual(detector.detect(self.frame), [])
        self.assertEqual([call.args for call in self.loader.call_args_list], [("yolo26s.pt",), ("yolo26s.pt",)])
        cpu.predict.assert_called_once_with(
            source=self.frame, classes=[0], conf=0.6, iou=0.55,
            imgsz=960, device="cpu", verbose=False,
        )

    def test_invalid_settings_do_not_load_weights(self):
        for options in ({"device": "mystery"}, {"image_size": 0}, {"image_size": 1.5},
                        {"iou": -0.1}, {"iou": float("nan")}, {"model_path": ""},
                        {"model_path": "  "}, {"model_path": None}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                PersonDetector(**options)
        self.loader.assert_not_called()


class ModelLoadingTests(unittest.TestCase):
    """Check package compatibility without loading torch or downloading weights."""

    def test_yolo26_rejects_old_package_before_constructing_model(self):
        constructor = Mock()
        with patch("detection.detector.version", return_value="8.3.99"), \
                patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=constructor)}):
            with self.assertRaisesRegex(RuntimeError, r"ultralytics>=8.4.0.*8.3.99"):
                load_model("yolo26n.pt")
        constructor.assert_not_called()

    def test_supported_yolo26_releases_load_requested_path(self):
        for installed in ("8.4.0", "8.4.218", "8.5.0"):
            for model_path in ("yolo26n.pt", "weights/yolo26s.pt"):
                with self.subTest(installed=installed, model_path=model_path):
                    constructor = Mock()
                    with patch("detection.detector.version", return_value=installed), \
                            patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=constructor)}):
                        self.assertIs(load_model(model_path), constructor.return_value)
                    constructor.assert_called_once_with(model_path)

    def test_baseline_and_custom_weights_keep_existing_loading_contract(self):
        for model_path in ("yolo11n.pt", "yolo11s.pt", "weights/custom.pt"):
            with self.subTest(model_path=model_path):
                constructor = Mock()
                with patch("detection.detector.version") as installed, \
                        patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=constructor)}):
                    self.assertIs(load_model(model_path), constructor.return_value)
                installed.assert_not_called()
                constructor.assert_called_once_with(model_path)


class DeviceSelectionTests(unittest.TestCase):
    def setUp(self):
        self.torch = Mock()
        self.torch.cuda.is_available.return_value = True
        self.torch.cuda.device_count.return_value = 2
        patch.dict("sys.modules", {"torch": self.torch}).start()
        self.addCleanup(patch.stopall)

    def test_auto_selects_first_gpu(self):
        self.assertEqual(select_device(), "cuda:0")

    def test_auto_selects_cpu_without_cuda(self):
        self.torch.cuda.is_available.return_value = False
        self.assertEqual(select_device(), "cpu")

    def test_explicit_cpu_does_not_probe_cuda(self):
        self.assertEqual(select_device("cpu"), "cpu")
        self.torch.cuda.is_available.assert_not_called()

    def test_explicit_index_selects_requested_gpu(self):
        for device in (1, "1", "cuda:1"):
            with self.subTest(device=device):
                self.assertEqual(select_device(device), "cuda:1")

    def test_missing_requested_gpu_falls_back(self):
        with self.assertLogs("detection.detector", level="WARNING"):
            self.assertEqual(select_device("cuda:2"), "cpu")
        self.torch.cuda.is_available.return_value = False
        with self.assertLogs("detection.detector", level="WARNING"):
            self.assertEqual(select_device("cuda:0"), "cpu")

    def test_cuda_probe_failure_falls_back(self):
        self.torch.cuda.is_available.side_effect = RuntimeError("driver failed")
        with self.assertLogs("detection.detector", level="WARNING"):
            self.assertEqual(select_device(), "cpu")

    def test_normalizes_aliases_and_rejects_invalid_devices(self):
        for device in ("cuda", "CUDA:0", "0", 0):
            self.assertEqual(normalize_device(device), "cuda:0")
        for device in ("", "gpu", "cuda:-1", "0,1", None):
            with self.subTest(device=device), self.assertRaises(ValueError):
                select_device(device)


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
