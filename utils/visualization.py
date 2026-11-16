"""Draw person detections on webcam footage."""

import cv2


def draw_detections(frame, detections):
    """Return an annotated copy, keeping the original frame for other processing."""
    annotated = frame.copy()
    for detection in detections:
        x1, y1, x2, y2 = detection.bbox
        # OpenCV colors use BGR order, so (0, 0, 255) draws a red outline.
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 255), 2)
        # Show confidence as a percentage; keep the label baseline inside the top edge.
        cv2.putText(
            annotated,
            f"Person {detection.confidence:.0%}",
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )
    return annotated


def draw_crowd_status(frame, count: int, crowd_level: str, fps: float | None = None):
    """Return a copy with people count, crowd level, and optional measured FPS."""
    annotated = frame.copy()
    # Keep the summary at a fixed position so it remains visible with no detections.
    cv2.putText(
        annotated,
        f"People: {count} | Crowd: {crowd_level}",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    if fps is not None:
        cv2.putText(
            annotated,
            f"FPS: {fps:.1f}",
            (10, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
    return annotated
