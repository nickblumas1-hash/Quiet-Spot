"""SQLite storage: one readings table, time-series style."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.environ.get("QS_DB", Path(__file__).resolve().parent.parent / "data" / "quietspot.db"))
BUSY_TIMEOUT_S = 10.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id   TEXT    NOT NULL,
    ts        INTEGER NOT NULL,          -- unix seconds (UTC)
    count     INTEGER NOT NULL,
    avg_conf  REAL,
    source    TEXT    NOT NULL           -- 'camera' | 'sim'
);
CREATE INDEX IF NOT EXISTS idx_readings_area_ts ON readings(area_id, ts);
CREATE INDEX IF NOT EXISTS idx_readings_area_source_ts ON readings(area_id, source, ts);
"""


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        # Dashboard readers must be able to run while the camera or history seeder
        # writes. WAL is persistent, so set it at startup, not on every request.
        c.execute("PRAGMA journal_mode=WAL").fetchone()
        c.executescript(SCHEMA)


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=BUSY_TIMEOUT_S)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
