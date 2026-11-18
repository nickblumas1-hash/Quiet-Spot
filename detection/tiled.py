"""Find small, far-away people by running YOLO on overlapping tiles of the frame.

YOLO shrinks every frame to 640 px wide before looking at it. In a wide shot
(for example a library atrium filmed from a balcony) people end up only a few
pixels tall and are missed. Cutting the frame into a grid of overlapping tiles
and running the detector on each tile makes everyone 2-3x bigger to the model.
Boxes found twice where tiles overlap are merged afterwards.
"""

from detection.detector import PersonDetection

MERGE_IOU = 0.45  # Boxes from neighbouring tiles that overlap this much are the same person.


def _iou(a, b) -> float:
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def tile_windows(width: int, height: int, cols: int, rows: int, overlap: float):
    """(x0, y0, x1, y1) for each tile, covering the whole frame with some overlap."""
    tile_w = round(width / (cols - (cols - 1) * overlap))
    tile_h = round(height / (rows - (rows - 1) * overlap))
    windows = []
    for row in range(rows):
        for col in range(cols):
            x0 = min(round(col * tile_w * (1 - overlap)), width - tile_w)
            y0 = min(round(row * tile_h * (1 - overlap)), height - tile_h)
            windows.append((x0, y0, x0 + tile_w, y0 + tile_h))
    return windows


class TiledDetector:
    """Wraps a PersonDetector; same detect(frame) -> list[PersonDetection] interface."""

    def __init__(self, detector, cols: int = 2, rows: int = 2, overlap: float = 0.2):
        if cols < 1 or rows < 1:
            raise ValueError("Tiles must be at least 1 x 1.")
        if not 0 <= overlap < 1:
            raise ValueError("Tile overlap must be between 0 and 1.")
        self.detector = detector
        self.cols, self.rows, self.overlap = cols, rows, overlap

    def detect(self, frame) -> list[PersonDetection]:
        if self.cols == 1 and self.rows == 1:
            return self.detector.detect(frame)
        height, width = frame.shape[:2]
        found = []
        for x0, y0, x1, y1 in tile_windows(width, height, self.cols, self.rows, self.overlap):
            for person in self.detector.detect(frame[y0:y1, x0:x1]):
                bx1, by1, bx2, by2 = person.bbox
                found.append(PersonDetection((bx1 + x0, by1 + y0, bx2 + x0, by2 + y0), person.confidence))
        # Keep the most confident box for each person seen in more than one tile.
        kept = []
        for person in sorted(found, key=lambda p: p.confidence, reverse=True):
            if all(_iou(person.bbox, other.bbox) < MERGE_IOU for other in kept):
                kept.append(person)
        return kept
