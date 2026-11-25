"""Configurable YOLO11 / YOLO26 person detection for OpenCV BGR frames."""

from dataclasses import dataclass
from importlib.metadata import version
import logging
from os import PathLike, fspath
from pathlib import Path

from config.settings import (
    CONFIDENCE_THRESHOLD, DEVICE, IMAGE_SIZE, IOU_THRESHOLD, MODEL_PATH, PERSON_CLASS_ID,
)


logger = logging.getLogger(__name__)


def normalize_model_path(model_path: str | PathLike) -> str:
    """Reject empty weights paths before importing inference libraries."""
    if not isinstance(model_path, (str, PathLike)):
        raise ValueError("Model must be a non-empty weights name or path.")
    value = fspath(model_path)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Model must be a non-empty weights name or path.")
    return value


def normalize_device(device):
    """Validate a single inference device without importing PyTorch."""
    value = str(device).strip().lower()
    if value in ("auto", "cpu"):
        return value
    if value == "cuda":
        return "cuda:0"
    index = value.removeprefix("cuda:")
    if index.isascii() and index.isdigit():
        return f"cuda:{int(index)}"
    raise ValueError("Device must be auto, cpu, cuda, or a GPU index (e.g. 0 or cuda:0).")


def select_device(device=DEVICE):
    """Choose CUDA when usable, or CPU on machines without a suitable GPU."""
    requested = normalize_device(device)
    if requested == "cpu":
        return "cpu"
    # Kept lazy so CLI help and camera-only utilities do not import PyTorch.
    import torch

    try:
        index = 0 if requested == "auto" else int(requested.split(":")[1])
        if torch.cuda.is_available() and index < torch.cuda.device_count():
            return f"cuda:{index}"
    except (RuntimeError, AssertionError) as error:
        logger.warning("CUDA detection failed; using CPU: %s", error)
        return "cpu"
    if requested != "auto":
        logger.warning("Requested device %s is unavailable; using CPU.", requested)
    return "cpu"


def _is_cuda_error(error):
    """Only retry accelerator errors; invalid frames and other bugs should surface."""
    message = str(error).lower()
    return any(term in message for term in (
        "cuda", "cudnn", "cublas", "cusolver", "nvrtc", "nvidia", "out of memory",
        "no kernel image",
    ))


@dataclass(frozen=True)
class PersonDetection:
    """One person's pixel bounds and model confidence, independent of YOLO tensors."""

    bbox: tuple[int, int, int, int]  # x1, y1, x2, y2 in frame pixels
    confidence: float


def load_model(model_path: str):
    # Keep camera utilities and CLI help usable without loading PyTorch.
    if Path(model_path).name.lower().startswith("yolo26"):
        # Keep version parsing lazy too; CLI help does not need inference dependencies.
        from packaging.version import Version

        installed = version("ultralytics")
        if Version(installed) < Version("8.4.0"):
            raise RuntimeError(
                f"YOLO26 requires ultralytics>=8.4.0 (installed: {installed}). "
                "Run python -m pip install -r requirements.txt, or select "
                "--model yolo11n.pt to retain the baseline."
            )
    from ultralytics import YOLO

    return YOLO(model_path)


class PersonDetector:
    """Load weights once and return only people above the confidence threshold."""

    def __init__(self, confidence=CONFIDENCE_THRESHOLD, model_path=MODEL_PATH, *,
                 device=DEVICE, image_size=IMAGE_SIZE, iou=IOU_THRESHOLD):
        if not 0 <= confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1.")
        if not 0 <= iou <= 1:
            raise ValueError("IoU must be between 0 and 1.")
        if not isinstance(image_size, int) or isinstance(image_size, bool) or image_size <= 0:
            raise ValueError("Image size must be a positive integer.")
        model_path = normalize_model_path(model_path)
        requested_device = normalize_device(device)
        self.confidence = confidence
        self.iou = iou
        self.image_size = image_size
        self.model_path = model_path
        try:
            self._model = load_model(model_path)
            self.device = select_device(requested_device)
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
                "(YOLO26 needs ultralytics>=8.4.0) "
                "and allow the first-run weights download, or place the weights "
                f"at that path. Details: {error}"
            ) from error
        logger.info(
            "YOLO configuration: model=%s requested_device=%s device=%s "
            "confidence=%s imgsz=%s iou=%s",
            self.model_path, requested_device, self.device,
            self.confidence, self.image_size, self.iou,
        )

    def _predict(self, frame):
        return self._model.predict(
            source=frame,
            classes=[PERSON_CLASS_ID],
            conf=self.confidence,
            iou=self.iou,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )

    def _predict_with_fallback(self, frame):
        try:
            return self._predict(frame)
        except Exception as error:
            if self.device == "cpu" or not _is_cuda_error(error):
                raise
            logger.warning("YOLO failed on %s; switching to CPU: %s", self.device, error)
            self.device = "cpu"
            # Ultralytics caches its predictor and backend after the first call.
            # Reload to avoid retaining a partially initialized CUDA predictor.
            self._model = None
            self._model = load_model(self.model_path)
            return self._predict(frame)

    def detect(self, frame) -> list[PersonDetection]:
        """Detect people in one frame; an empty list means no confident people."""
        try:
            # Filter at inference time so unrelated object classes are excluded.
            results = self._predict_with_fallback(frame)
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
