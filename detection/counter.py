"""Count the filtered person detections in a single frame."""

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from detection.detector import PersonDetection


class PeopleCounter:
    """Return the current frame's count, without accumulating across frames."""

    def count(self, detections: Sequence["PersonDetection"]) -> int:
        """Count people already filtered by PersonDetector."""
        return len(detections)
