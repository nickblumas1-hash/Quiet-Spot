"""Pretrained YOLO11n person detection for OpenCV BGR frames."""

from dataclasses import dataclass

from config.settings import CONFIDENCE_THRESHOLD, IOU_THRESHOLD, MODEL_PATH, PERSON_CLASS_ID


@dataclass(frozen=True)
class PersonDetection:
    """One person's pixel bounds and model confidence, independent of YOLO tensors."""

    bbox: tuple[int, int, int, int]  # x1, y1, x2, y2 in frame pixels
    confidence: float


def load_model(model_path):
    # Keep camera utilities and CLI help usable without loading PyTorch.
    from ultralytics import YOLO

    return YOLO(model_path)


class PersonDetector:
    """Load weights once and return only people above the confidence threshold."""

    def __init__(self, confidence=CONFIDENCE_THRESHOLD, model_path=MODEL_PATH):
        if not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")
        self.confidence = confidence
        try:
            self._model = load_model(model_path)
        except Exception as error:
            if getattr(error, "winerror", None) == 4551:
                raise RuntimeError(
                    "Windows Application Control blocked a PyTorch DLL (WinError 4551). "
                    "The device's application-control policy must allow the PyTorch "
                    "binaries before YOLO can start. Ask the device administrator "
                    "to review the CodeIntegrity/Operational log and approve the "
                    "installation. Verify afterward with: python -c \"import torch\". "
                    "Downloading model weights will not resolve this policy block. "
                    f"Details: {error}"
                ) from error
            raise RuntimeError(
                f"Cannot load YOLO model '{model_path}'. Install requirements.txt "
                "and allow the first-run weights download, or place the weights "
                f"at that path. Details: {error}"
            ) from error

    def detect(self, frame) -> list[PersonDetection]:
        """Detect people in one frame; an empty list means no confident people."""
        try:
            # Filter at inference time so unrelated object classes are excluded.
            results = self._model.predict(
                source=frame,
                classes=[PERSON_CLASS_ID],
                conf=self.confidence,
                iou=IOU_THRESHOLD,  # Merge overlapping boxes more readily than YOLO's 0.7 default.
                verbose=False,
            )
            people = []
            for result in results:
                if result.boxes is None:
                    continue
                # Move results to CPU before converting tensor values to Python lists.
                boxes = result.boxes.cpu()
                for bbox, score, class_id in zip(
                    boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist()
                ):
                    # Enforce the public filtering contract when reading model output.
                    if int(class_id) == PERSON_CLASS_ID and score >= self.confidence:
                        people.append(PersonDetection(
                            # OpenCV drawing functions expect integer pixel coordinates.
                            bbox=tuple(round(value) for value in bbox),
                            confidence=float(score),
                        ))
            return people
        except Exception as error:
            raise RuntimeError(f"YOLO person detection failed: {error}") from error
