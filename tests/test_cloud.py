"""Hosting the user view (Render): only the camera laptop, holding the key, may post counts."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

PUBLIC = {"x-forwarded-for": "1.2.3.4"}  # Render (like Cloudflare) adds this to every request


class CloudKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            raise unittest.SkipTest("Backend requirements are not installed.")
        from backend import db, main
        cls.main, cls.db = main, db
        cls._tmp = tempfile.TemporaryDirectory()
        cls._real = db.DB_PATH
        db.DB_PATH = Path(cls._tmp.name) / "t.db"
        cls.client = TestClient(main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.db.DB_PATH = cls._real
        cls._tmp.cleanup()

    def post(self, headers):
        return self.client.post("/api/areas/test/readings", json={"count": 4}, headers=headers)

    def test_hosted_site_only_accepts_counts_with_the_key(self):
        with patch.object(self.main, "CAMERA_KEY", "s3cret"):
            self.assertEqual(self.post(PUBLIC).status_code, 403)
            self.assertEqual(self.post({**PUBLIC, "x-qs-key": "wrong"}).status_code, 403)
            self.assertEqual(self.post({**PUBLIC, "x-qs-key": "s3cret"}).status_code, 201)
            # The key opens the readings endpoint only, never the admin pages.
            r = self.client.get("/api/camera", headers={**PUBLIC, "x-qs-key": "s3cret"})
            self.assertEqual(r.status_code, 403)

    def test_laptop_backend_without_a_key_works_as_before(self):
        with patch.object(self.main, "CAMERA_KEY", None):
            self.assertEqual(self.post({}).status_code, 201)
            self.assertEqual(self.post(PUBLIC).status_code, 403)  # public visitors still can't post

    def test_render_requires_a_key_even_without_proxy_headers(self):
        with patch.object(self.main, "ON_RENDER", True), patch.object(self.main, "CAMERA_KEY", None):
            self.assertEqual(self.post({}).status_code, 403)
            self.assertEqual(self.client.get("/api/campus").status_code, 200)

    def test_demo_uses_detection_time_for_live_counts(self):
        now = int(time.time())
        path = "/api/areas/test/readings"
        headers = {"x-qs-key": "camera-key"}
        reading = {"count": 0, "timestamp": now}

        def demo():
            campus = self.client.get("/api/campus").json()
            return next(a for b in campus["buildings"] for a in b["areas"] if a["id"] == "test")

        with patch.object(self.main, "ON_RENDER", True), patch.object(self.main, "CAMERA_KEY", "camera-key"):
            with patch.object(self.main.time, "time", return_value=now):
                self.assertEqual(self.client.post(path, json=reading, headers=headers).status_code, 201)
                older = {"count": 4, "timestamp": now - 1}
                self.assertEqual(self.client.post(path, json=older, headers=headers).status_code, 201)
                future = {"count": 9, "timestamp": now + self.main.CAMERA_CLOCK_SKEW_S + 1}
                self.assertEqual(self.client.post(path, json=future, headers=headers).status_code, 422)
                current = demo()
                self.assertEqual((current["live"], current["count"]), (True, 0))

            with patch.object(self.main.time, "time", return_value=now + self.main.LIVE_WINDOW_S + 1):
                self.assertEqual(self.client.post(path, json=reading, headers=headers).status_code, 201)
                self.assertFalse(demo()["live"])


class CloudPublishingTests(unittest.TestCase):
    def test_counts_go_to_both_the_laptop_and_the_cloud(self):
        import app
        from utils.publisher import PublisherGroup
        group = app.make_publisher("test", "http://127.0.0.1:8000", "https://example.onrender.com", "k")
        self.assertIsInstance(group, PublisherGroup)
        cloud, local = group.publishers
        self.assertTrue(local.url.startswith("http://127.0.0.1:8000/"))
        self.assertEqual((cloud.url, cloud.api_key), ("https://example.onrender.com/api/areas/test/readings", "k"))
        self.assertIs(type(app.make_publisher("test", "http://127.0.0.1:8000")).__name__, "CountPublisher")

    def test_cloud_defaults_to_demo1_with_local_admin(self):
        import app
        area = {"id": "test", "name": "Demo 1", "building": "Demo"}
        with (
            patch.dict("os.environ", {"QS_CAMERA_KEY": "camera-key"}),
            patch.object(app, "start_backend_in_background"),
            patch.object(app, "fetch_areas", return_value=[area]),
            patch.object(app, "start_demo2_feed") as demo2,
            patch.object(app, "run_preview") as preview,
            patch.object(app.tunnel_state, "public_url", None),
            patch("builtins.print"),
        ):
            self.assertEqual(app.main([
                "--serve", "--no-window", "--cloud", "https://example.onrender.com",
                "--device", "cpu", "--imgsz", "960", "--iou", "0.6", "--model", "custom.pt",
            ]), 0)
        self.assertEqual(preview.call_args.kwargs["area_id"], "test")
        self.assertEqual(demo2.call_args.args[:2], (str(app.DEMO2_VIDEO), "test2"))
        for call_args in (preview.call_args, demo2.call_args):
            self.assertEqual(call_args.kwargs["device"], "cpu")
            self.assertEqual(call_args.kwargs["image_size"], 960)
            self.assertEqual(call_args.kwargs["iou"], 0.6)
            self.assertEqual(call_args.kwargs["model_path"], "custom.pt")
        cloud, local = preview.call_args.args[4].publishers
        self.assertEqual((cloud.area_id, cloud.api_key), ("test", "camera-key"))
        self.assertEqual((local.area_id, local.api_key), ("test", "camera-key"))

    def test_cloud_needs_https_and_a_key(self):
        import app
        with patch("sys.stderr"), patch.dict("os.environ", {}, clear=False):
            with self.assertRaises(SystemExit):
                app.main(["--cloud", "http://example.com", "--cloud-key", "k"])
            with self.assertRaises(SystemExit):
                app.main(["--cloud", "https://example.onrender.com", "--cloud-key", ""])


if __name__ == "__main__":
    unittest.main()
