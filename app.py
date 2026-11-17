"""Run local YOLO11n webcam person detection with ``python app.py``.

Add ``--area w2`` to publish the live count to the Quiet Spot backend, and
``--serve`` to start that backend in the same process (one-command demo).
With ``--serve``, the boxed video also streams to the admin page
(localhost:8000/detect.html); add ``--no-window`` to skip the OpenCV pop-up,
and ``--public`` for an https link (student page only) that phones can open.
"""

import argparse
import sys
import time

import cv2

from camera.cameraHandler import CameraHandler
from config.settings import (
    API_URL,
    CONFIDENCE_THRESHOLD,
    CROWD_HIGH_THRESHOLD,
    CROWD_MODERATE_THRESHOLD,
    SMOOTHING_WINDOW,
)
from detection.classifier import CrowdClassifier
from detection.counter import PeopleCounter
from detection.dedupe import suppress_nested
from detection.detector import PersonDetector
from detection.smoother import CountSmoother
from utils import frame_buffer
from utils.publisher import CountPublisher, fetch_areas, start_backend_in_background
from utils.tunnel import QuickTunnel
from utils.visualization import draw_crowd_status, draw_detections
from ui.dashboard import Dashboard


WINDOW_NAME = "Xcelerate - Dashboard (Q or Esc to quit)"
STREAM_MAX_WIDTH = 960  # Downscale streamed frames so the admin page stays smooth.
STREAM_JPEG_QUALITY = 80


def encode_for_stream(frame):
    """JPEG-encode an annotated frame for the admin page, downscaled if wide."""
    height, width = frame.shape[:2]
    if width > STREAM_MAX_WIDTH:
        scale = STREAM_MAX_WIDTH / width
        frame = cv2.resize(frame, (STREAM_MAX_WIDTH, round(height * scale)), interpolation=cv2.INTER_AREA)
    ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, STREAM_JPEG_QUALITY])
    return jpeg.tobytes() if ok else None


def draw_publish_status(frame, text: str, ok: bool):
    """Show whether counts are reaching the backend, bottom-left of the frame."""
    height = frame.shape[0]
    (width, text_height), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
    y = height - 16
    cv2.rectangle(frame, (8, y - text_height - 10), (24 + width, y + baseline + 4), (0, 0, 0), -1)
    color = (80, 200, 80) if ok else (60, 160, 255)  # BGR: green when live, amber otherwise
    cv2.putText(frame, text, (16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    return frame


def run_preview(
    camera_index: int = 0,
    confidence: float = CONFIDENCE_THRESHOLD,
    moderate_threshold: int = CROWD_MODERATE_THRESHOLD,
    high_threshold: int = CROWD_HIGH_THRESHOLD,
    publisher: CountPublisher | None = None,
    show_window: bool = True,
    stream: frame_buffer.FrameBuffer | None = None,
    area_id: str | None = None,
):
    """Detect, count, and classify each frame, releasing resources on every exit."""
    dashboard = Dashboard(WINDOW_NAME) if show_window else None
    try:
        # Reuse these objects across frames so model weights load only once.
        classifier = CrowdClassifier(moderate_threshold, high_threshold)
        counter = PeopleCounter()
        detector = PersonDetector(confidence=confidence)
        # Median of recent frames so one missed detection doesn't flicker the count.
        smoother = CountSmoother(SMOOTHING_WINDOW)
        if publisher is not None:
            publisher.start()
        # The context manager releases the webcam on normal exits and errors.
        with CameraHandler(camera_index) as camera:
            if dashboard is not None:
                dashboard.start()
            fps, last_frame_at = 0.0, time.monotonic()
            while True:
                frame = camera.read_frame()
                # Count only the people that pass the detector's confidence filter.
                people = suppress_nested(detector.detect(frame))
                # This frame's count drives the window overlay and crowd label, as before.
                count = counter.count(people)
                crowd_level = classifier.classify(count)
                # The website gets a steadier count: the median of recent frames.
                steady_count = smoother.add(count)
                avg_confidence = None
                if (publisher is not None or stream is not None) and people:
                    avg_confidence = sum(person.confidence for person in people) / len(people)
                if publisher is not None:
                    publisher.update(steady_count, avg_confidence)
                # Exponential moving average keeps the streamed FPS readout steady.
                now = time.monotonic()
                instant_fps = 1 / max(now - last_frame_at, 1e-6)
                fps = instant_fps if fps == 0 else 0.9 * fps + 0.1 * instant_fps
                last_frame_at = now
                # Show whether counts are reaching the backend (window and admin video).
                shown = frame
                if publisher is not None:
                    shown = draw_publish_status(
                        frame.copy(), publisher.status, publisher.last_error is None
                    )
                if stream is not None:
                    annotated = draw_crowd_status(draw_detections(shown, people), count, crowd_level)
                    jpeg = encode_for_stream(annotated)
                    if jpeg is not None:
                        stream.publish(jpeg, {
                            "count": steady_count,
                            "confidence": round(avg_confidence, 3) if avg_confidence is not None else None,
                            "confidences": [round(person.confidence, 3) for person in people],
                            "crowd_level": crowd_level,
                            "area_id": area_id,
                            "fps": round(fps, 1),
                            "model": "YOLO11n",
                        })
                if dashboard is None:
                    continue  # Headless: stop with Ctrl+C in the terminal.
                # Jacob's dashboard draws the boxes, count and measured FPS in the window.
                if not dashboard.show(shown, people, count, crowd_level):
                    break
    finally:
        if publisher is not None:
            publisher.stop()
        # Close preview windows even if model loading or frame processing fails.
        if dashboard is not None:
            dashboard.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Detect people in live webcam footage with YOLO11n.")
    parser.add_argument(
        "--camera", type=int, default=0,
        help="Camera index (default: 0, the default webcam).",
    )
    parser.add_argument(
        "--confidence", type=float, default=CONFIDENCE_THRESHOLD,
        help=f"Minimum person confidence from 0 to 1 (default: {CONFIDENCE_THRESHOLD}).",
    )
    parser.add_argument(
        "--moderate-threshold", type=int, default=CROWD_MODERATE_THRESHOLD,
        help=f"Minimum count for Moderate crowd (default: {CROWD_MODERATE_THRESHOLD}).",
    )
    parser.add_argument(
        "--high-threshold", type=int, default=CROWD_HIGH_THRESHOLD,
        help=f"Minimum count for High crowd (default: {CROWD_HIGH_THRESHOLD}).",
    )
    parser.add_argument(
        "--area",
        help="Study area this camera covers, e.g. w2. Publishes the live count to the backend.",
    )
    parser.add_argument(
        "--api", default=API_URL,
        help=f"Backend URL to publish to (default: {API_URL}).",
    )
    parser.add_argument(
        "--serve", action="store_true",
        help="Also start the backend in this process (no second terminal needed).",
    )
    parser.add_argument(
        "--no-window", action="store_true",
        help="Don't open the OpenCV window; watch the boxed video on the admin page instead (needs --serve).",
    )
    parser.add_argument(
        "--public", action="store_true",
        help="Share the student page at a public https link via Cloudflare (needs --serve and cloudflared).",
    )
    parser.add_argument(
        "--list-areas", action="store_true",
        help="Print the backend's area ids and exit.",
    )
    args = parser.parse_args(argv)
    # Reject invalid options before loading weights or opening the webcam.
    if not 0 <= args.confidence <= 1:
        parser.error("--confidence must be between 0 and 1")
    if not 0 < args.moderate_threshold < args.high_threshold:
        parser.error("crowd thresholds must satisfy 0 < --moderate-threshold < --high-threshold")
    if args.no_window and not args.serve:
        parser.error("--no-window needs --serve, otherwise there is nowhere to watch the video")
    if args.public and not args.serve:
        parser.error("--public needs --serve, so there is a local backend to share")
    if args.serve:
        try:
            start_backend_in_background()
        except RuntimeError as error:
            print(f"Application error: {error}", file=sys.stderr)
            return 1
        args.api = "http://127.0.0.1:8000"
        print(f"Backend running: student page at {args.api}  (API docs at {args.api}/docs)")
    if args.list_areas:
        try:
            areas = fetch_areas(args.api)
        except RuntimeError as error:
            print(f"Application error: {error}", file=sys.stderr)
            return 1
        for area in areas:
            print(f"{area['id']:>4}  {area['building']} - {area['name']} (capacity {area['capacity']})")
        return 0
    publisher = None
    if args.area:
        try:
            ids = {area["id"]: area for area in fetch_areas(args.api)}
            if args.area not in ids:
                parser.error(f"unknown --area '{args.area}'. Run with --list-areas to see valid ids.")
            area = ids[args.area]
            print(f"Publishing live counts to {area['building']} - {area['name']}.")
        except RuntimeError as error:
            # Keep the camera usable offline; the overlay shows the backend status.
            print(f"Warning: {error}", file=sys.stderr)
        publisher = CountPublisher(args.area, api_url=args.api)
    tunnel = None
    if args.public:
        tunnel = QuickTunnel(port=8000)
        try:
            print("Opening a public link with Cloudflare...")
            url = tunnel.start()
        except RuntimeError as error:
            print(f"Application error: {error}", file=sys.stderr)
            return 1
        print(f"Public student page: {url}  (QR code on the admin page; admin and video stay private)")
    try:
        if args.no_window:
            print("Loading YOLO11n and starting webcam. Press Ctrl+C here to stop.")
        else:
            print("Loading YOLO11n and starting webcam. Press Q or Esc, or close the window to stop.")
        if args.serve:
            print(f"Live YOLO view: {args.api}/detect.html")
        run_preview(
            args.camera, args.confidence, args.moderate_threshold, args.high_threshold, publisher,
            show_window=not args.no_window,
            stream=frame_buffer.latest if args.serve else None,
            area_id=args.area,
        )
    except KeyboardInterrupt:
        print("\nWebcam stopped.")
    except (RuntimeError, cv2.error) as error:
        print(f"Application error: {error}", file=sys.stderr)
        return 1
    finally:
        if tunnel is not None:
            tunnel.stop()  # Close the public link whenever the camera stops.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
