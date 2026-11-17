"""Hosting the user view (Render): only the camera laptop, holding the key, may post counts."""

import tempfile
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


class CloudPublishingTests(unittest.TestCase):
    def test_counts_go_to_both_the_laptop_and_the_cloud(self):
        import app
        from utils.publisher import PublisherGroup
        group = app.make_publisher("test", "http://127.0.0.1:8000", "https://example.onrender.com", "k")
        self.assertIsInstance(group, PublisherGroup)
        local, cloud = group.publishers
        self.assertTrue(local.url.startswith("http://127.0.0.1:8000/"))
        self.assertEqual((cloud.url, cloud.api_key), ("https://example.onrender.com/api/areas/test/readings", "k"))
        self.assertIs(type(app.make_publisher("test", "http://127.0.0.1:8000")).__name__, "CountPublisher")

    def test_cloud_needs_https_and_a_key(self):
        import app
        with patch("sys.stderr"), patch.dict("os.environ", {}, clear=False):
            with self.assertRaises(SystemExit):
                app.main(["--cloud", "http://example.com", "--cloud-key", "k"])
            with self.assertRaises(SystemExit):
                app.main(["--cloud", "https://example.onrender.com", "--cloud-key", ""])


if __name__ == "__main__":
    unittest.main()
