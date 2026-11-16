"""Count the filtered person detections in a single frame."""

from collections.abc import Sequence
from typing import TYPE_CHECKING

# This import is only needed by type checkers, keeping counting independent of YOLO.
if TYPE_CHECKING:
    from detection.detector import PersonDetection


class PeopleCounter:
    """Return the current frame's count, without accumulating across frames."""

    def count(self, detections: Sequence["PersonDetection"]) -> int:
        """Count people already filtered by PersonDetector."""
        # Each entry represents one person in this frame, including zero for no detections.
        return len(detections)
