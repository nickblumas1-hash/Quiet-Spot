"""Run local YOLO person detection with ``python app.py`` (YOLO11n baseline).

Select YOLO11s, YOLO26n, YOLO26s or custom weights with ``--model``.

Add ``--area w2`` to publish the live count to the Quiet Spot backend, and
``--serve`` to start that backend in the same process (one-command demo).
Add ``--video clip.mp4`` to count people in a recorded clip instead of the
webcam (a backup for demos). With ``--serve``, the boxed video also streams to the admin page
(localhost:8000/detect.html); add ``--no-window`` to skip the OpenCV pop-up,
and ``--public`` for an https link (student page only) that phones can open.
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

import cv2

from camera.cameraHandler import CAMERA_BACKENDS, CameraHandler
from camera.video_source import VideoFileSource
from config.settings import (
    API_URL,
    CAMERA_BACKEND,
    CAMERA_FPS,
    CAMERA_HEIGHT,
    CAMERA_INDEX,
    CAMERA_WIDTH,
    CONFIDENCE_THRESHOLD,
    CROWD_HIGH_THRESHOLD,
    CROWD_MODERATE_THRESHOLD,
    DEVICE,
    IMAGE_SIZE,
    IOU_THRESHOLD,
    MODEL_PATH,
    SMOOTHING_WINDOW,
)
from detection.classifier import CrowdClassifier
from detection.counter import PeopleCounter
from detection.dedupe import suppress_nested
from detection.detector import PersonDetector, normalize_device, normalize_model_path
from detection.tiled import TiledDetector
from detection.zones import ZoneDetector, load_zones, zone_pixels
from detection.smoother import CountSmoother
from utils import frame_buffer
from utils import tunnel as tunnel_state
from utils.publisher import CountPublisher, PublisherGroup, fetch_areas, start_backend_in_background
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


DEMO2_CONFIDENCE = 0.25  # Far-away people in a wide clip score lower; tiles + dedupe keep it honest.
DEMO2_TILES = (2, 2)
DEMO2_VIDEO = Path(__file__).resolve().parent / "demo_videos" / "library.mp4"
ZONE_CONFIDENCE = 0.3    # Existing demo zone tuning; annotated accuracy evaluation is still required.


def draw_zones(frame, zones):
    """Outline the counting zones so viewers see what is (and isn't) counted."""
    height, width = frame.shape[:2]
    for zone in zones or []:
        x0, y0, x1, y1 = zone_pixels(zone, width, height)
        cv2.rectangle(frame, (x0, y0), (x1, y1), (0, 215, 255), max(2, width // 640))
    return frame


def stream_view(frame, people, zones=None):
    """Shrink a big frame (e.g. 4K) to stream size *before* drawing, so boxes and
    labels stay thick and readable on the admin page. Returns (frame, people)."""
    height, width = frame.shape[:2]
    if width <= STREAM_MAX_WIDTH:
        return draw_zones(frame.copy(), zones), people
    scale = STREAM_MAX_WIDTH / width
    small = cv2.resize(frame, (STREAM_MAX_WIDTH, round(height * scale)), interpolation=cv2.INTER_AREA)
    scaled = [type(p)(tuple(round(v * scale) for v in p.bbox), p.confidence) for p in people]
    return draw_zones(small, zones), scaled


def make_detector(confidence: float, video: str | None = None, **detector_options):
    """Demo 2 counts within configured zones, or overlapping tiles without zones."""
    zones = load_zones(video) if video else None
    if zones:
        return ZoneDetector(PersonDetector(confidence=ZONE_CONFIDENCE, **detector_options), zones), zones
    return TiledDetector(PersonDetector(confidence=confidence, **detector_options), *DEMO2_TILES), None


def make_publisher(area_id: str | None, api_url: str, cloud_url: str | None = None,
                   cloud_key: str | None = None, *, local_key: str | None = None):
    """Counts go to the laptop's backend, and also to the cloud copy (Render) if given."""
    local = CountPublisher(area_id, api_url=api_url, api_key=local_key)
    if not cloud_url:
        return local
    cloud = CountPublisher(area_id, api_url=cloud_url, api_key=cloud_key, timeout=5.0)
    return PublisherGroup([cloud, local])


def start_demo2_feed(video: str, area_id: str, api_url: str, speed: float, stream,
                     moderate_threshold: int = CROWD_MODERATE_THRESHOLD,
                     high_threshold: int = CROWD_HIGH_THRESHOLD,
                     cloud_url: str | None = None, cloud_key: str | None = None,
                     local_key: str | None = None, *, model_path=MODEL_PATH,
                     device=DEVICE, image_size=IMAGE_SIZE, iou=IOU_THRESHOLD):
    """Run YOLO on a looping clip in the background as a second camera (Demo 2).

    Loads its own model copy, counts people on overlapping tiles (the clip is a
    wide shot with small, far-away people), and publishes to its own area and
    video feed. Returns (thread, stop_event, publisher).
    """
    import threading

    classifier = CrowdClassifier(moderate_threshold, high_threshold)
    publisher = make_publisher(area_id, api_url, cloud_url, cloud_key, local_key=local_key)
    stop = threading.Event()

    def loop():
        counter, smoother = PeopleCounter(), CountSmoother(SMOOTHING_WINDOW)
        fps, last = 0.0, time.monotonic()
        try:
            detector, zones = make_detector(
                DEMO2_CONFIDENCE, video, model_path=model_path,
                device=device, image_size=image_size, iou=iou,
            )
            with VideoFileSource(video, speed=speed) as source:
                publisher.start()
                if stream is not None:
                    stream.attach_publisher(publisher)
                while not stop.is_set():
                    frame = source.read_frame()
                    people = suppress_nested(detector.detect(frame))
                    count = counter.count(people)
                    crowd_level = classifier.classify(count)
                    steady = smoother.add(count)
                    conf = sum(p.confidence for p in people) / len(people) if people else None
                    publisher.update(steady, conf)
                    now = time.monotonic()
                    inst = 1 / max(now - last, 1e-6)
                    fps = inst if fps == 0 else 0.9 * fps + 0.1 * inst
                    last = now
                    if stream is not None:
                        shown, boxes = stream_view(frame, people, zones)
                        shown = draw_publish_status(shown, publisher.status, publisher.last_error is None)
                        jpeg = encode_for_stream(draw_crowd_status(draw_detections(shown, boxes), count, crowd_level))
                        if jpeg is not None:
                            stream.publish(jpeg, {
                                "count": steady,
                                "confidence": round(conf, 3) if conf is not None else None,
                                "confidences": [round(p.confidence, 3) for p in people],
                                "crowd_level": crowd_level, "area_id": area_id,
                                "fps": round(fps, 1), "model": Path(model_path).stem, "source": "video",
                            }, original_jpeg=encode_for_stream(frame))
        except Exception as error:  # Keep Demo 1 running even if the clip fails.
            print(f"Demo 2 stopped: {error}", file=sys.stderr)
        finally:
            if stream is not None:
                stream.attach_publisher(None)
            publisher.stop()

    thread = threading.Thread(target=loop, name="demo2-feed", daemon=True)
    thread.start()
    return thread, stop, publisher


def run_preview(
    camera_index: int = CAMERA_INDEX,
    confidence: float = CONFIDENCE_THRESHOLD,
    moderate_threshold: int = CROWD_MODERATE_THRESHOLD,
    high_threshold: int = CROWD_HIGH_THRESHOLD,
    publisher: CountPublisher | PublisherGroup | None = None,
    show_window: bool = True,
    stream: frame_buffer.FrameBuffer | None = None,
    area_id: str | None = None,
    video: str | None = None,
    video_speed: float = 1.0,
    *,
    model_path: str = MODEL_PATH,
    device: str = DEVICE,
    image_size: int = IMAGE_SIZE,
    iou: float = IOU_THRESHOLD,
    camera_width: int = CAMERA_WIDTH,
    camera_height: int = CAMERA_HEIGHT,
    camera_fps: int = CAMERA_FPS,
    camera_backend: str = CAMERA_BACKEND,
):
    """Detect, count, and classify each frame, releasing resources on every exit."""
    dashboard = Dashboard(WINDOW_NAME) if show_window else None
    try:
        # Reuse these objects across frames so model weights load only once.
        classifier = CrowdClassifier(moderate_threshold, high_threshold)
        counter = PeopleCounter()
        # Resolve the tuned zone threshold before constructing/logging the detector.
        zones = load_zones(video) if video else None
        effective_confidence = ZONE_CONFIDENCE if zones and confidence == CONFIDENCE_THRESHOLD else confidence
        detector = PersonDetector(
            confidence=effective_confidence, model_path=model_path, device=device,
            image_size=image_size, iou=iou,
        )
        # A recorded clip with counting zones only counts inside them (see detection/zones.py).
        if zones:
            detector = ZoneDetector(detector, zones)
        # Median of recent frames so one missed detection doesn't flicker the count.
        smoother = CountSmoother(SMOOTHING_WINDOW)
        if publisher is not None:
            publisher.start()
        # The context manager releases the webcam on normal exits and errors.
        # A recorded clip stands in for the webcam when --video is given (demo backup).
        source = VideoFileSource(video, speed=video_speed) if video else CameraHandler(
            camera_index, width=camera_width, height=camera_height,
            fps=camera_fps, backend=camera_backend,
        )
        with source as camera:
            if stream is not None:
                stream.attach_publisher(publisher)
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
                shown = draw_zones(frame.copy(), zones) if zones else frame
                if publisher is not None:
                    shown = draw_publish_status(
                        shown if zones else frame.copy(), publisher.status, publisher.last_error is None
                    )
                if stream is not None:
                    view, boxes = stream_view(frame, people, zones)
                    if publisher is not None:
                        view = draw_publish_status(view, publisher.status, publisher.last_error is None)
                    annotated = draw_crowd_status(draw_detections(view, boxes), count, crowd_level)
                    jpeg = encode_for_stream(annotated)
                    if jpeg is not None:
                        stream.publish(jpeg, {
                            "count": steady_count,
                            "confidence": round(avg_confidence, 3) if avg_confidence is not None else None,
                            "confidences": [round(person.confidence, 3) for person in people],
                            "crowd_level": crowd_level,
                            "area_id": area_id,
                            "fps": round(fps, 1),
                            "model": Path(model_path).stem,
                        }, original_jpeg=encode_for_stream(frame))
                if dashboard is None:
                    continue  # Headless: stop with Ctrl+C in the terminal.
                # Jacob's dashboard draws the boxes, count and measured FPS in the window.
                if not dashboard.show(shown, people, count, crowd_level):
                    break
    finally:
        if stream is not None:
            stream.attach_publisher(None)
        if publisher is not None:
            publisher.stop()
        # Close preview windows even if model loading or frame processing fails.
        if dashboard is not None:
            dashboard.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Detect people in webcam footage or video with YOLO11 / YOLO26.")
    parser.add_argument(
        "--camera", type=int, default=CAMERA_INDEX,
        help=f"Camera index (default: {CAMERA_INDEX}; USB cameras can also be index 0).",
    )
    parser.add_argument("--camera-backend", choices=CAMERA_BACKENDS, default=CAMERA_BACKEND,
                        help=f"Capture backend (default: {CAMERA_BACKEND}); auto lets OpenCV choose.")
    parser.add_argument("--width", type=int, default=CAMERA_WIDTH,
                        help=f"Requested camera width (default: {CAMERA_WIDTH}).")
    parser.add_argument("--height", type=int, default=CAMERA_HEIGHT,
                        help=f"Requested camera height (default: {CAMERA_HEIGHT}).")
    parser.add_argument("--fps", type=int, default=CAMERA_FPS,
                        help=f"Requested camera FPS (default: {CAMERA_FPS}).")
    parser.add_argument("--device", default=DEVICE,
                        help="Inference device: auto, cpu, cuda, or GPU index such as 0/cuda:0. "
                             "Falls back to CPU if CUDA is unavailable or fails.")
    parser.add_argument("--model", default=MODEL_PATH,
                        help="YOLO weights: yolo11n.pt, yolo11s.pt, yolo26n.pt, yolo26s.pt, "
                             f"or a custom path (default: {MODEL_PATH}).")
    parser.add_argument("--imgsz", type=int, default=IMAGE_SIZE,
                        help=f"YOLO inference image size (default: {IMAGE_SIZE}).")
    parser.add_argument("--iou", type=float, default=IOU_THRESHOLD,
                        help=f"NMS box overlap threshold, 0-1 (default: {IOU_THRESHOLD}); "
                             "may not apply to YOLO26 end-to-end inference.")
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
        "--video",
        help="Count people in a recorded clip instead of the webcam (loops). Backup for demos.",
    )
    parser.add_argument(
        "--cloud",
        help="Also send counts to the hosted user view, e.g. https://quiet-spot.onrender.com. "
             "Its link becomes the QR code on the admin page.",
    )
    parser.add_argument(
        "--cloud-key", default=os.environ.get("QS_CAMERA_KEY"),
        help="Secret that lets this laptop post counts to --cloud (default: the QS_CAMERA_KEY variable).",
    )
    demo2_options = parser.add_mutually_exclusive_group()
    demo2_options.add_argument(
        "--demo2",
        help="Use this looping clip for Demo 2. The Render demo defaults to demo_videos/library.mp4.",
    )
    demo2_options.add_argument(
        "--no-demo2", action="store_true",
        help="Run the Render demo without its bundled Demo 2 clip.",
    )
    parser.add_argument(
        "--demo2-area", default="test2",
        help="Study area Demo 2 counts for (default: test2).",
    )
    parser.add_argument(
        "--demo2-speed", type=float, default=1.0,
        help="Playback speed for the Demo 2 clip (default: 1, normal speed).",
    )
    parser.add_argument(
        "--speed", type=float, default=1.0,
        help="Playback speed for --video: 1 is normal, 0.25 is quarter speed (default: 1).",
    )
    parser.add_argument(
        "--area",
        help="Study area this camera covers, e.g. w2. With --cloud, defaults to test (Demo 1).",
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
    try:
        args.device = normalize_device(args.device)
        args.model = normalize_model_path(args.model)
    except ValueError as error:
        parser.error(str(error))
    if args.camera < 0:
        parser.error("--camera must be a non-negative index")
    if min(args.width, args.height, args.fps, args.imgsz) <= 0:
        parser.error("--width, --height, --fps, and --imgsz must be positive integers")
    if not 0 <= args.iou <= 1:
        parser.error("--iou must be between 0 and 1")
    if not 0 <= args.confidence <= 1:
        parser.error("--confidence must be between 0 and 1")
    if not 0 < args.moderate_threshold < args.high_threshold:
        parser.error("crowd thresholds must satisfy 0 < --moderate-threshold < --high-threshold")
    if args.no_window and not args.serve:
        parser.error("--no-window needs --serve, otherwise there is nowhere to watch the video")
    if args.public and not args.serve:
        parser.error("--public needs --serve, so there is a local backend to share")
    if not 0 < args.speed <= 4:
        parser.error("--speed must be between 0 and 4 (e.g. 0.25 for quarter speed)")
    if not 0 < args.demo2_speed <= 4:
        parser.error("--demo2-speed must be between 0 and 4")
    if args.demo2 and not Path(args.demo2).is_file():
        parser.error(f"can't find the Demo 2 video file '{args.demo2}'")
    if args.cloud:
        args.cloud = args.cloud.rstrip("/")
        if not args.cloud.startswith("https://"):
            parser.error("--cloud must be the https:// link of the hosted site")
        if not args.cloud_key:
            parser.error("--cloud needs --cloud-key (the same secret set as QS_CAMERA_KEY on Render)")
        if args.area is None:
            args.area = "test"
        if (
            args.serve and args.area == "test" and not args.video
            and not args.demo2 and not args.no_demo2 and DEMO2_VIDEO.is_file()
        ):
            args.demo2 = str(DEMO2_VIDEO)
    if args.video and not Path(args.video).is_file():
        parser.error(f"can't find the video file '{args.video}'")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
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
    local_key = os.environ.get("QS_CAMERA_KEY") if args.serve else None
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
        publisher = make_publisher(args.area, args.api, args.cloud, args.cloud_key, local_key=local_key)
    elif args.serve:
        publisher = make_publisher(None, args.api, local_key=local_key)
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
    if args.cloud:
        tunnel_state.public_url = args.cloud  # the fixed link is what judges should scan
        print(f"Sending counts to {args.cloud}. The preview shows Render's publishing status.")
    demo2 = None
    if args.demo2:
        try:
            print(f"Starting Demo 2: {args.demo2} on a loop ({args.demo2_speed:g}x speed) -> {args.demo2_area}")
            demo2 = start_demo2_feed(
                args.demo2, args.demo2_area, args.api, args.demo2_speed,
                stream=frame_buffer.for_feed("2") if args.serve else None,
                moderate_threshold=args.moderate_threshold, high_threshold=args.high_threshold,
                cloud_url=args.cloud, cloud_key=args.cloud_key, local_key=local_key,
                model_path=args.model, device=args.device, image_size=args.imgsz, iou=args.iou,
            )
        except RuntimeError as error:
            print(f"Warning: Demo 2 didn't start: {error}", file=sys.stderr)
    try:
        what = f"video {args.video} (looping{f', {args.speed:g}x speed' if args.speed != 1 else ''})" if args.video else "webcam"
        if args.no_window:
            print(f"Loading {args.model} and starting {what}. Press Ctrl+C here to stop.")
        else:
            print(f"Loading {args.model} and starting {what}. Press Q or Esc, or close the window to stop.")
        if args.serve:
            print(f"Live YOLO view: {args.api}/detect.html")
        run_preview(
            args.camera, args.confidence, args.moderate_threshold, args.high_threshold, publisher,
            show_window=not args.no_window,
            stream=frame_buffer.latest if args.serve else None,
            area_id=args.area,
            video=args.video,
            video_speed=args.speed,
            model_path=args.model, device=args.device, image_size=args.imgsz, iou=args.iou,
            camera_width=args.width, camera_height=args.height,
            camera_fps=args.fps, camera_backend=args.camera_backend,
        )
    except KeyboardInterrupt:
        print("\nVideo stopped." if args.video else "\nWebcam stopped.")
    except (RuntimeError, cv2.error) as error:
        print(f"Application error: {error}", file=sys.stderr)
        return 1
    finally:
        if demo2 is not None:
            demo2[1].set()  # Stop the Demo 2 clip with the main camera.
            demo2[0].join(timeout=3)
        if tunnel is not None:
            tunnel.stop()  # Close the public link whenever the camera stops.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
