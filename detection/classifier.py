"""Classify per-frame counts using configurable person-count thresholds."""

from config.settings import CROWD_HIGH_THRESHOLD, CROWD_MODERATE_THRESHOLD


class CrowdClassifier:
    """Thresholds are inclusive lower bounds for Moderate and High crowds."""

    def __init__(
        self,
        moderate_threshold: int = CROWD_MODERATE_THRESHOLD,
        high_threshold: int = CROWD_HIGH_THRESHOLD,
    ):
        if (
            type(moderate_threshold) is not int
            or type(high_threshold) is not int
            or not 0 < moderate_threshold < high_threshold
        ):
            raise ValueError("Crowd thresholds must be integers with 0 < moderate < high.")
        self.moderate_threshold = moderate_threshold
        self.high_threshold = high_threshold

    def classify(self, count: int) -> str:
        """Return Low, Moderate, or High for a non-negative person count."""
        if type(count) is not int or count < 0:
            raise ValueError("Person count must be a non-negative integer.")
        if count >= self.high_threshold:
            return "High"
        if count >= self.moderate_threshold:
            return "Moderate"
        return "Low"
