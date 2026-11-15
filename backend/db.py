"""SQLite storage: one readings table, time-series style."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.environ.get("QS_DB", Path(__file__).resolve().parent.parent / "data" / "quietspot.db"))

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
"""


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
