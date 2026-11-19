"""Exercise concurrent dashboard reads, camera writes and history seeding."""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import db


def insert_camera(conn, count):
    conn.execute(
        "INSERT INTO readings(area_id, ts, count, source) VALUES (?, ?, ?, 'camera')",
        ("test", 1_800_000_000, count),
    )


class DatabaseConcurrencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        path_patch = patch.object(db, "DB_PATH", Path(temporary.name) / "test.db")
        path_patch.start()
        self.addCleanup(path_patch.stop)
        db.init()

    def test_camera_write_commits_while_dashboard_read_transaction_is_open(self):
        with db.connect() as conn:
            insert_camera(conn, 1)

        committed = threading.Event()

        def send_camera_reading():
            with db.connect() as conn:
                insert_camera(conn, 2)
            committed.set()

        with ThreadPoolExecutor(max_workers=1) as workers:
            with db.connect() as reader:
                reader.execute("BEGIN")
                self.assertEqual(reader.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 1)
                sending = workers.submit(send_camera_reading)
                try:
                    # A dashboard snapshot must not hold camera commits hostage.
                    write_completed = committed.wait(2)
                    self.assertEqual(reader.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 1)
                finally:
                    reader.rollback()
            sending.result(timeout=5)
        self.assertTrue(write_completed, "Camera write waited for the dashboard reader to close")
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 2)

    def test_dashboard_reads_committed_data_while_camera_write_is_pending(self):
        with db.connect() as conn:
            insert_camera(conn, 1)

        def read_count():
            with db.connect() as conn:
                return conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0]

        with ThreadPoolExecutor(max_workers=1) as workers:
            with db.connect() as writer:
                insert_camera(writer, 2)
                reading = workers.submit(read_count)
                self.assertEqual(reading.result(timeout=2), 1)
        self.assertEqual(read_count(), 2)

    def test_failed_write_rolls_back_and_releases_the_connection(self):
        with self.assertRaisesRegex(RuntimeError, "abandon this reading"):
            with db.connect() as conn:
                insert_camera(conn, 9)
                raise RuntimeError("abandon this reading")
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 0)
            insert_camera(conn, 2)
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT count FROM readings").fetchone()[0], 2)

    def test_camera_can_publish_while_next_area_history_is_being_generated(self):
        try:
            from backend import main
        except ImportError:
            self.skipTest("Backend requirements are not installed.")

        generating_second_area = threading.Event()
        resume_generation = threading.Event()
        camera_committed = threading.Event()

        def generate_count(area, dt):
            if area["id"] == "w2":
                generating_second_area.set()
                if not resume_generation.wait(5):
                    raise TimeoutError("Test did not resume history generation")
            return 1

        def seed_history():
            with db.connect() as conn:
                main.fill_sim(conn, 1_800_000_000)

        def publish_camera():
            with db.connect() as conn:
                insert_camera(conn, 3)
            camera_committed.set()

        areas = {key: main.AREAS[key] for key in ("w1", "w2")}
        with (
            patch.object(main, "AREAS", areas),
            patch.object(main, "SEED_DAYS", 0),
            patch.object(main, "synthetic_count", side_effect=generate_count),
        ):
            with ThreadPoolExecutor(max_workers=2) as workers:
                seeding = workers.submit(seed_history)
                publishing = None
                try:
                    self.assertTrue(generating_second_area.wait(2), "Second area's generation did not start")
                    publishing = workers.submit(publish_camera)
                    published_during_generation = camera_committed.wait(2)
                finally:
                    resume_generation.set()
                seeding.result(timeout=5)
                if publishing is not None:
                    publishing.result(timeout=5)
        self.assertTrue(published_during_generation, "History generation kept a database writer lock")

    def test_concurrent_history_callers_see_committed_seed_without_duplicate_rows(self):
        try:
            from backend import main
        except ImportError:
            self.skipTest("Backend requirements are not installed.")

        now = 1_800_000_000
        first_seeded = threading.Event()
        close_first_connection = threading.Event()
        second_seeded = threading.Event()

        def first_request():
            with db.connect() as conn:
                main.fill_sim(conn, now)
                first_seeded.set()
                if not close_first_connection.wait(5):
                    raise TimeoutError("Test did not release the first request")

        def second_request():
            with db.connect() as conn:
                main.fill_sim(conn, now)
            second_seeded.set()

        # One area and one bucket keep the test about transaction coordination,
        # rather than the cost of generating weeks of synthetic history.
        with patch.object(main, "AREAS", {"w2": main.AREAS["w2"]}), patch.object(main, "SEED_DAYS", 0):
            with ThreadPoolExecutor(max_workers=2) as workers:
                first = workers.submit(first_request)
                second = None
                try:
                    self.assertTrue(first_seeded.wait(2), "Initial history generation did not finish")
                    second = workers.submit(second_request)
                    second_completed = second_seeded.wait(2)
                finally:
                    close_first_connection.set()
                first.result(timeout=5)
                if second is not None:
                    second.result(timeout=5)

        self.assertTrue(second_completed, "Seeding left uncommitted writes in the first request")
        with db.connect() as conn:
            rows = conn.execute("SELECT area_id, ts, COUNT(*) FROM readings WHERE source='sim' GROUP BY area_id, ts").fetchall()
        self.assertEqual([tuple(row) for row in rows], [("w2", now - now % main.BUCKET_S, 1)])

    def test_startup_history_dashboard_requests_and_camera_posts_can_run_together(self):
        try:
            from fastapi.testclient import TestClient
            from backend import main
        except ImportError:
            self.skipTest("Backend requirements are not installed.")

        with patch.object(main, "CAMERA_KEY", None), patch.object(main, "ON_RENDER", False):
            # Entering the client starts full history generation on this empty DB.
            with TestClient(main.app) as client:
                def request(index):
                    if index % 2 == 0:
                        response = client.get("/api/campus")
                        return response.status_code, 200
                    response = client.post("/api/areas/test/readings", json={"count": 4, "avg_conf": 0.85})
                    return response.status_code, 201

                with ThreadPoolExecutor(max_workers=6) as workers:
                    results = list(workers.map(request, range(24)))
                for index, (status, expected) in enumerate(results):
                    with self.subTest(request=index):
                        self.assertEqual(status, expected)
                campus = client.get("/api/campus").json()
                area = next(a for b in campus["buildings"] for a in b["areas"] if a["id"] == "test")
                self.assertEqual((area["count"], area["live"], area["confidence"]), (4, True, 0.85))


if __name__ == "__main__":
    unittest.main()
