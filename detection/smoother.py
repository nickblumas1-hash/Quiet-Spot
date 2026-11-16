"""Steady per-frame people counts before they are shown or published."""

from collections import deque
from statistics import median


class CountSmoother:
    """Report the median of the last few frame counts.

    A single missed or doubled detection would otherwise make the live count
    flicker on the student page. The median ignores one-frame outliers while
    still following real changes within a few frames.
    """

    def __init__(self, window: int = 5):
        if type(window) is not int or window < 1:
            raise ValueError("Smoothing window must be a positive integer.")
        self._counts = deque(maxlen=window)

    def add(self, count: int) -> int:
        """Record one frame's count and return the smoothed count."""
        if type(count) is not int or count < 0:
            raise ValueError("Count must be a non-negative integer.")
        self._counts.append(count)
        # Round half up so an even-length window still returns a whole person.
        return int(median(self._counts) + 0.5)
