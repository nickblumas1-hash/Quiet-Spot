"""Check the busyness score, the 'compared to usual' hint, the test camera and the new student page."""

import tempfile
import time
import unittest
from pathlib import Path


class BusynessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from fastapi.testclient import TestClient
        except ImportError:
            raise unittest.SkipTest("Backend requirements are not installed.")
        cls._tmp = tempfile.TemporaryDirectory()
        from backend import db, main

        cls.main = main
        cls._real_db_path = db.DB_PATH
        db.DB_PATH = Path(cls._tmp.name) / "test.db"
        main._cache.clear()
        cls.client = TestClient(main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        from backend import db

        cls.client.__exit__(None, None, None)
        db.DB_PATH = cls._real_db_path
        cls.main._cache.clear()
        cls._tmp.cleanup()

    def area(self, area_id):
        campus = self.client.get("/api/campus").json()
        return next(a for b in campus["buildings"] for a in b["areas"] if a["id"] == area_id)

    def test_building_forecast_covers_the_day(self):
        today = self.client.get("/api/buildings/weldon/today").json()
        self.assertEqual(today["name"], "Weldon Library")
        self.assertEqual([h["hour"] for h in today["hours"]], list(range(7, 24)))
        whens = {h["when"] for h in today["hours"]}
        self.assertTrue(whens <= {"past", "now", "future"})
        for h in today["hours"]:
            if h["busyness"] is not None:
                self.assertTrue(0 <= h["busyness"] <= 100)
        self.assertEqual(self.client.get("/api/buildings/nope/today").status_code, 404)

    def test_new_test_camera_has_no_forecast_yet(self):
        hours = self.client.get("/api/buildings/test/today").json()["hours"]
        self.assertTrue(all(h["busyness"] is None for h in hours if h["when"] != "now"))

    def test_levels_follow_the_score(self):
        level = self.main.level
        self.assertEqual([level(s)["label"] for s in (0, 39, 40, 74, 75, 100, None)],
                         ["Quiet", "Quiet", "Moderate", "Moderate", "Busy", "Busy", "Camera offline"])

    def test_every_simulated_spot_has_a_score_from_0_to_100(self):
        campus = self.client.get("/api/campus").json()
        for building in campus["buildings"]:
            for a in building["areas"]:
                if a["kind"] == "test":
                    continue
                with self.subTest(area=a["id"]):
                    self.assertTrue(0 <= a["busyness"] <= 100)
                    self.assertIn(a["vs_usual"], (None, "Quieter than usual", "About usual", "Busier than usual"))

    def test_score_is_relative_to_the_spots_own_busiest_level(self):
        now = int(time.time())
        with self.main.db.connect() as conn:
            peak = self.main.busiest_level(conn, "m1", now)
            self.assertEqual(self.main.busyness(conn, "m1", peak, now), 100)
            self.assertEqual(self.main.busyness(conn, "m1", 0, now), 0)
            self.assertEqual(self.main.busyness(conn, "m1", peak * 3, now), 100)  # capped

    def test_test_camera_is_offline_until_a_camera_reports(self):
        a = self.area("test")
        self.assertEqual((a["live"], a["busyness"], a["level"]["label"]), (False, None, "Camera offline"))
        self.client.post("/api/areas/test/readings", json={"count": 2, "avg_conf": 0.8})
        a = self.area("test")
        self.assertTrue(a["live"])
        self.assertEqual(a["busyness"], 25)  # 2 people of the seeded "busy" level of 8
        self.assertEqual(a["level"]["label"], "Quiet")

    def test_test_camera_has_no_simulated_history(self):
        with self.main.db.connect() as conn:
            sims = conn.execute("SELECT COUNT(*) FROM readings WHERE area_id='test' AND source='sim'").fetchone()[0]
        self.assertEqual(sims, 0)

    def test_home_serves_the_new_student_page_and_keeps_jacobs_original(self):
        home = self.client.get("/")
        if not (self.main.FRONTEND / "student.html").is_file():
            self.skipTest("student.html not present")
        self.assertIn("Campus right now", home.text)
        original = self.client.get("/index.html")
        if original.status_code == 200:
            self.assertNotIn("Campus right now", original.text)
            self.assertIn("@view-transition", original.text)


if __name__ == "__main__":
    unittest.main()
