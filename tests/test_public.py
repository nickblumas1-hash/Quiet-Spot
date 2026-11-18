"""Check the public link: tunnel visitors see only the student page; the laptop sees everything."""

import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from utils import tunnel
from utils.tunnel import QuickTunnel, find_url

# What Cloudflare adds to every request that arrives through the tunnel.
VIA_TUNNEL = {"cf-connecting-ip": "203.0.113.7", "cf-ray": "8a1b2c3d4e5f-YYZ", "x-forwarded-for": "203.0.113.7"}


class FindUrlTests(unittest.TestCase):
    def test_reads_the_link_from_cloudflared_output(self):
        line = "2026-11-16T23:30:01Z INF |  https://brave-otter-seven-maple.trycloudflare.com              |"
        self.assertEqual(find_url(line), "https://brave-otter-seven-maple.trycloudflare.com")

    def test_ignores_other_log_lines_and_lookalikes(self):
        for line in ("INF Starting tunnel", "https://www.cloudflare.com/website-terms/",
                     "https://evil.example.com/?x=trycloudflare.com"):
            with self.subTest(line=line):
                self.assertIsNone(find_url(line))


class QuickTunnelTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmp.cleanup()
        tunnel.public_url = None

    def fake_cloudflared(self, body: str) -> list[str]:
        """A stand-in for cloudflared: a tiny Python script that prints like it does."""
        script = os.path.join(self._tmp.name, "fake_cloudflared.py")
        with open(script, "w") as handle:
            handle.write(textwrap.dedent(body))
        return [sys.executable, script]

    def test_start_captures_the_link_and_stop_clears_it(self):
        command = self.fake_cloudflared("""
            import sys, time
            print("INF Requesting new quick Tunnel on trycloudflare.com...", flush=True)
            print("INF |  https://quiet-spot-demo.trycloudflare.com  |", flush=True)
            time.sleep(30)
        """)
        quick = QuickTunnel()
        quick.command = command
        self.assertEqual(quick.start(timeout=10), "https://quiet-spot-demo.trycloudflare.com")
        self.assertEqual(tunnel.public_url, "https://quiet-spot-demo.trycloudflare.com")
        process = quick.process
        quick.stop()
        self.assertIsNotNone(process.poll())  # cloudflared is no longer running
        self.assertIsNone(tunnel.public_url)

    def test_no_link_in_time_is_a_clear_error(self):
        quick = QuickTunnel()
        quick.command = self.fake_cloudflared("import time; print('INF starting', flush=True); time.sleep(30)")
        with self.assertRaisesRegex(RuntimeError, "no public link"):
            quick.start(timeout=1)
        self.assertIsNone(quick.process)

    def test_missing_cloudflared_explains_how_to_install(self):
        with self.assertRaisesRegex(RuntimeError, "winget install Cloudflare.cloudflared"):
            QuickTunnel(executable="cloudflared-not-installed-xyz").start()


class PublicLockdownTests(unittest.TestCase):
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

        cls.client = TestClient(main.app)
        cls.client.__enter__()  # runs startup: creates and seeds the database

    @classmethod
    def tearDownClass(cls):
        from backend import db

        cls.client.__exit__(None, None, None)
        db.DB_PATH = cls._real_db_path
        cls._tmp.cleanup()

    def tearDown(self):
        tunnel.public_url = None

    def test_tunnel_visitors_cannot_reach_admin_video_or_writes(self):
        blocked = [
            ("GET", "/detect.html"), ("GET", "/DETECT.HTML"), ("GET", "/detect-live.js"),
            ("GET", "/api/stream"), ("GET", "/api/camera"), ("GET", "/api/share"),
            ("GET", "/api/stream?feed=2&view=original"),
            ("PUT", "/api/camera?feed=1"),
            ("GET", "/docs"), ("GET", "/openapi.json"),
            ("POST", "/api/areas/w2/readings"), ("OPTIONS", "/api/campus"),
        ]
        for method, path in blocked:
            with self.subTest(method=method, path=path):
                response = self.client.request(method, path, headers=VIA_TUNNEL, json={"count": 99})
                self.assertEqual(response.status_code, 403)

    def test_tunnel_visitors_get_the_student_page_and_its_data(self):
        for path in ("/api/campus", "/api/areas", "/api/areas/w2", "/api/health"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, headers=VIA_TUNNEL).status_code, 200)

    def test_a_blocked_write_changes_nothing(self):
        before = self.client.get("/api/areas/w2").json()["live"]
        self.client.post("/api/areas/w2/readings", headers=VIA_TUNNEL, json={"count": 42})
        self.assertEqual(self.client.get("/api/areas/w2").json()["live"], before)

    def test_the_laptop_itself_keeps_full_access(self):
        self.assertEqual(self.client.get("/api/camera").status_code, 200)
        self.assertEqual(self.client.get("/api/share").status_code, 200)
        self.assertEqual(self.client.post("/api/areas/w2/readings", json={"count": 1}).status_code, 201)

    def test_phones_never_see_the_admin_toggle(self):
        local = self.client.get("/")
        if local.status_code == 404:
            self.skipTest("frontend-samples/ not found")
        public = self.client.get("/", headers=VIA_TUNNEL)
        self.assertEqual(public.status_code, 200)
        self.assertNotIn("detect.html", public.text)  # no link to the admin page at all
        self.assertIn('class="views-nav"', local.text)  # the laptop keeps the toggle

    def test_share_gives_link_and_qr_only_while_public(self):
        self.assertEqual(self.client.get("/api/share").json(), {"url": None, "qr_svg": None})
        tunnel.public_url = "https://quiet-spot-demo.trycloudflare.com"
        share = self.client.get("/api/share").json()
        self.assertEqual(share["url"], "https://quiet-spot-demo.trycloudflare.com")
        try:
            import segno  # noqa: F401
        except ImportError:
            return
        self.assertTrue(share["qr_svg"].startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
