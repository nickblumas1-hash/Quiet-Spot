"""Check count publishing against a stub server and the real backend, without a webcam."""

import json
import socket
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from utils.publisher import CountPublisher, fetch_areas


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class RecordingHandler(BaseHTTPRequestHandler):
    """Accept POSTs for area 'w2', 404 anything else, and remember request bodies."""

    received = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        RecordingHandler.received.append((self.path, body))
        self.send_response(201 if self.path == "/api/areas/w2/readings" else 404)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class CountPublisherStubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), RecordingHandler)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        RecordingHandler.received.clear()

    def test_sends_latest_count_and_rounded_confidence(self):
        publisher = CountPublisher("w2", api_url=self.url)
        publisher.update(2, 0.5)
        with patch("utils.publisher.time.time", return_value=1_800_000_000):
            publisher.update(3, 0.87654)  # only the newest value is sent
        self.assertTrue(publisher.send_once())
        self.assertEqual(RecordingHandler.received,
                         [("/api/areas/w2/readings", {"count": 3, "timestamp": 1_800_000_000, "avg_conf": 0.877})])
        self.assertIsNone(publisher.last_error)
        self.assertTrue(publisher.status.startswith("Live -> w2"))

    def test_no_people_sends_count_without_confidence(self):
        publisher = CountPublisher("w2", api_url=self.url)
        with patch("utils.publisher.time.time", return_value=1_800_000_000):
            publisher.update(0, None)
        publisher.send_once()
        self.assertEqual(RecordingHandler.received[-1][1], {"count": 0, "timestamp": 1_800_000_000})

    def test_nothing_is_sent_before_the_first_frame(self):
        self.assertFalse(CountPublisher("w2", api_url=self.url).send_once())
        self.assertEqual(RecordingHandler.received, [])

    def test_reassignment_and_pause_do_not_reuse_the_old_area_or_reading(self):
        publisher = CountPublisher("test", api_url=self.url)
        publisher.update(5)
        publisher.set_area("w2")
        self.assertFalse(publisher.send_once())
        publisher.update(3)
        self.assertTrue(publisher.send_once())
        publisher.set_area(None)
        publisher.update(9)
        self.assertFalse(publisher.send_once())
        self.assertEqual([(path, body["count"]) for path, body in RecordingHandler.received],
                         [("/api/areas/w2/readings", 3)])

    def test_unknown_area_is_reported_not_raised(self):
        publisher = CountPublisher("zz", api_url=self.url)
        publisher.update(1)
        self.assertFalse(publisher.send_once())
        self.assertEqual(publisher.status, "Not publishing (unknown area)")

    def test_offline_backend_is_reported_not_raised(self):
        publisher = CountPublisher("w2", api_url=f"http://127.0.0.1:{free_port()}", timeout=0.5)
        publisher.update(1)
        self.assertFalse(publisher.send_once())
        self.assertEqual(publisher.status, "Not publishing (backend offline)")

    def test_background_thread_sends_until_stopped(self):
        with CountPublisher("w2", api_url=self.url, interval=0.05) as publisher:
            publisher.update(5)
            time.sleep(0.3)
        sent = len(RecordingHandler.received)
        self.assertGreaterEqual(sent, 3)
        time.sleep(0.2)
        self.assertEqual(len(RecordingHandler.received), sent)  # stopped means stopped

    def test_invalid_arguments_are_rejected(self):
        with self.assertRaises(ValueError):
            CountPublisher("")
        with self.assertRaises(ValueError):
            CountPublisher("w2", interval=0)


class BackendIntegrationTests(unittest.TestCase):
    """Publish into the real FastAPI backend and read it back as the student page does."""

    @classmethod
    def setUpClass(cls):
        try:
            import uvicorn  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("Backend requirements are not installed.")
        cls._tmp = tempfile.TemporaryDirectory()
        from backend import db

        # Throwaway database so tests never touch the real demo data.
        cls._real_db_path = db.DB_PATH
        db.DB_PATH = Path(cls._tmp.name) / "test.db"
        from utils.publisher import start_backend_in_background

        cls.port = free_port()
        cls.server = start_backend_in_background(port=cls.port)
        cls.url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        from backend import db

        cls.server.should_exit = True
        time.sleep(0.3)
        db.DB_PATH = cls._real_db_path
        cls._tmp.cleanup()

    def test_area_list_matches_the_campus(self):
        ids = {area["id"] for area in fetch_areas(self.url)}
        self.assertIn("w2", ids)
        self.assertIn("test", ids)  # the demo camera's own area
        self.assertEqual(len(ids), 31)

    def test_published_count_goes_live_on_the_student_feed(self):
        publisher = CountPublisher("w2", api_url=self.url)
        publisher.update(4, 0.8)
        self.assertTrue(publisher.send_once())
        with urllib.request.urlopen(f"{self.url}/api/campus") as response:
            campus = json.load(response)
        area = next(a for b in campus["buildings"] for a in b["areas"] if a["id"] == "w2")
        self.assertEqual((area["count"], area["live"], area["confidence"]), (4, True, 0.8))


if __name__ == "__main__":
    unittest.main()
