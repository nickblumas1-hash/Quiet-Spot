"""Check the YOLO frame buffer and the admin stream endpoints without a webcam."""

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from utils.frame_buffer import FrameBuffer

FAKE_JPEG = b"\xff\xd8fake-jpeg\xff\xd9"


class FrameBufferTests(unittest.TestCase):
    def test_inactive_until_first_frame(self):
        buffer = FrameBuffer()
        self.assertFalse(buffer.is_active())
        self.assertEqual(buffer.snapshot(), {"active": False})

    def test_publish_makes_stats_and_frame_available(self):
        buffer = FrameBuffer()
        buffer.publish(FAKE_JPEG, {"count": 3, "area_id": "w2"})
        self.assertEqual(buffer.snapshot(), {"count": 3, "area_id": "w2", "active": True})
        self.assertEqual(buffer.wait_for_frame(0, timeout=0.1), (1, FAKE_JPEG))

    def test_wait_returns_only_newer_frames(self):
        buffer = FrameBuffer()
        buffer.publish(FAKE_JPEG, {})
        self.assertIsNone(buffer.wait_for_frame(1, timeout=0.1))  # nothing newer yet
        threading.Timer(0.05, buffer.publish, args=(b"next", {})).start()
        self.assertEqual(buffer.wait_for_frame(1, timeout=1), (2, b"next"))

    def test_goes_inactive_when_frames_stop(self):
        buffer = FrameBuffer()
        buffer.publish(FAKE_JPEG, {})
        time.sleep(0.15)
        self.assertFalse(buffer.is_active(max_age=0.1))


class StreamEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            raise unittest.SkipTest("Backend requirements are not installed.")
        cls._tmp = tempfile.TemporaryDirectory()
        from backend import db, main

        # Point the backend at a throwaway database for this test class.
        cls._real_db_path = db.DB_PATH
        db.DB_PATH = Path(cls._tmp.name) / "test.db"
        from utils import frame_buffer

        cls.frames = frame_buffer.latest
        cls.client = TestClient(main.app)
        cls.client.__enter__()  # runs startup: creates and seeds the database

    @classmethod
    def tearDownClass(cls):
        from backend import db

        cls.client.__exit__(None, None, None)
        db.DB_PATH = cls._real_db_path
        cls._tmp.cleanup()

    def setUp(self):
        # Fresh shared buffer state for each test.
        from utils import frame_buffer
        for buffer in frame_buffer.feeds.values():
            buffer.__init__()

    def test_camera_status_is_inactive_without_yolo(self):
        status = self.client.get("/api/camera").json()
        self.assertFalse(status["active"])
        self.assertEqual(status["feeds"], [])

    def test_stream_refuses_when_no_camera_is_running(self):
        response = self.client.get("/api/stream")
        self.assertEqual(response.status_code, 503)
        self.assertIn("app.py --serve", response.json()["detail"])

    def test_camera_status_reports_yolo_stats(self):
        self.frames.publish(FAKE_JPEG, {"count": 2, "confidence": 0.8, "area_id": "w2"})
        status = self.client.get("/api/camera").json()
        self.assertEqual({k: status[k] for k in ("count", "confidence", "area_id", "active")},
                         {"count": 2, "confidence": 0.8, "area_id": "w2", "active": True})
        # Same busyness scale the student page shows.
        self.assertEqual(status["area"]["building"], "Weldon Library")
        self.assertIn(status["area"]["level"]["label"], ("Quiet", "Moderate", "Busy"))

    def test_demo2_is_a_separate_feed(self):
        from utils import frame_buffer
        frame_buffer.for_feed("2").publish(FAKE_JPEG, {"count": 7, "area_id": "test2"})
        self.assertFalse(self.client.get("/api/camera").json()["active"])  # Demo 1 is off
        demo2 = self.client.get("/api/camera?feed=2").json()
        self.assertTrue(demo2["active"])
        self.assertEqual(demo2["feeds"], ["2"])
        self.assertEqual(demo2["area"]["name"], "Demo 2")
        self.assertEqual(self.client.get("/api/stream").status_code, 503)

    def test_pages_load_the_newest_hook_script(self):
        import re
        response = self.client.get("/detect.html")
        if response.status_code == 404:
            self.skipTest("frontend-samples/ not found")
        self.assertEqual(response.headers["cache-control"], "no-cache")
        self.assertRegex(response.text, r'<script src="detect-live\.js\?v=\d+"></script>')
        self.assertEqual(len(re.findall(r'src="detect-live\.js', response.text)), 1)

    def test_admin_waits_for_yolo_and_serves_its_active_video(self):
        from html.parser import HTMLParser

        class PageElements(HTMLParser):
            def __init__(self, html):
                super().__init__()
                self.scripts = []
                self.images = {}
                self.feed(html)

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "script" and "src" in attrs:
                    self.scripts.append(attrs["src"])
                if tag == "img":
                    self.images[attrs.get("id")] = attrs.get("src")

        waiting = self.client.get("/detect.html")
        self.assertEqual(waiting.status_code, 200)
        self.assertIn("Waiting for YOLO", waiting.text)
        self.assertNotIn("qs-yolo", PageElements(waiting.text).images)

        self.frames.publish(FAKE_JPEG, {"count": 2, "area_id": "w2"})
        live = self.client.get("/detect.html")
        page = PageElements(live.text)
        self.assertEqual(page.images["qs-yolo"], "/api/stream")
        self.assertIn("Camera live", live.text)
        self.assertTrue(all(src.startswith("detect-live.js?v=") for src in page.scripts))

    def test_local_admin_can_reassign_or_pause_one_feed(self):
        from app import make_publisher
        from utils import frame_buffer

        publisher = make_publisher("test", "http://localhost:8000", "https://example.onrender.com", "key")
        self.frames.attach_publisher(publisher)
        self.frames.publish(FAKE_JPEG, {"area_id": "test"})
        second = make_publisher("test2", "http://localhost:8000")
        frame_buffer.for_feed("2").attach_publisher(second)
        headers = {"host": "localhost:8000", "origin": "http://localhost:8000"}
        path = "/api/camera?feed=1"
        self.assertEqual(self.client.put(path, json={"area_id": "bad-id"}, headers=headers).status_code, 404)
        self.assertEqual(self.client.put(path, json={"area_id": "w2"}, headers={**headers, "origin": "https://example.com"}).status_code, 403)
        self.assertEqual(self.client.put(path, json={"area_id": "w2"}, headers=headers).json(), {"area_id": "w2"})
        status = self.client.get(path).json()
        self.assertEqual((status["area_id"], status["can_change_area"]), ("w2", True))
        self.assertTrue(all(p.url.endswith("/areas/w2/readings") for p in publisher.publishers))
        self.assertEqual(second.area_id, "test2")

        self.assertEqual(self.client.put(path, json={"area_id": None}, headers=headers).status_code, 200)
        self.assertIsNone(self.client.get(path).json()["area_id"])
        self.assertTrue(all(p.url is None for p in publisher.publishers))

    def test_stream_sends_the_latest_frame_as_mjpeg(self):
        self.frames.publish(FAKE_JPEG, {"count": 1})
        with self.client.stream("GET", "/api/stream") as response:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.headers["content-type"].startswith("multipart/x-mixed-replace"))
            first = next(response.iter_bytes())
        self.assertIn(b"Content-Type: image/jpeg", first)
        self.assertIn(FAKE_JPEG, first)

    def test_original_stream_returns_the_unannotated_frame_for_the_selected_feed(self):
        from utils import frame_buffer

        self.frames.publish(FAKE_JPEG, {}, original_jpeg=b"first-feed")
        frame_buffer.for_feed("2").publish(FAKE_JPEG, {}, original_jpeg=b"second-feed")
        with self.client.stream("GET", "/api/stream?feed=2&view=original") as response:
            self.assertEqual(response.status_code, 200)
            body = next(response.iter_bytes())
        self.assertIn(b"second-feed", body)
        self.assertNotIn(FAKE_JPEG, body)
        self.assertNotIn(b"first-feed", body)


if __name__ == "__main__":
    unittest.main()
