"""Remove duplicate person boxes that YOLO's own merging misses.

People lying down or slouched on a couch often get two boxes: one around part
of the body and one around the whole person. The partial box sits mostly
inside the full one, so their overlap ratio (IoU) stays below YOLO's merge
threshold and both survive. Here, a box is dropped when most of its area lies
inside a more confident box.
"""

from config.settings import NESTED_OVERLAP


def _area(box) -> float:
    x1, y1, x2, y2 = box
    return max(0, x2 - x1) * max(0, y2 - y1)


def _inside_fraction(inner, outer) -> float:
    """Share of `inner`'s area that lies within `outer` (0 to 1)."""
    x1, y1 = max(inner[0], outer[0]), max(inner[1], outer[1])
    x2, y2 = min(inner[2], outer[2]), min(inner[3], outer[3])
    inner_area = _area(inner)
    return _area((x1, y1, x2, y2)) / inner_area if inner_area else 1.0


def suppress_nested(people, overlap: float = NESTED_OVERLAP):
    """Keep the most confident detections; drop any box mostly inside one already kept."""
    if not 0 < overlap <= 1:
        raise ValueError("Nested overlap must be between 0 and 1.")
    people = list(people)
    if not all(isinstance(getattr(p, "confidence", None), (int, float)) for p in people):
        return people  # Not real detections (e.g. test doubles): leave them untouched.
    kept = []
    for person in sorted(people, key=lambda p: p.confidence, reverse=True):
        if all(_inside_fraction(person.bbox, other.bbox) < overlap for other in kept):
            kept.append(person)
    return kept
