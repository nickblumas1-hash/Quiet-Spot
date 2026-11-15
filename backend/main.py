"""Quiet Spot API.

Run from the repo root:
    uvicorn backend.main:app --reload --port 8000
Then open http://localhost:8000 (student view) and /detect.html (camera/admin).
"""
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from .campus import CAMPUS, all_areas
from .simulate import SLOT_MIN, synthetic_count

TZ = ZoneInfo("America/Toronto")
LIVE_WINDOW_S = 60          # a camera reading this recent makes an area "live"
HISTORY_POINTS = 24         # sparkline length the frontend expects
BUCKET_S = SLOT_MIN * 60    # 5-minute buckets
SEED_DAYS = 7

AREAS = {a["id"]: a for _, a in all_areas()}
BUILDING_OF = {a["id"]: b for b, a in all_areas()}

app = FastAPI(title="Quiet Spot API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- helpers ----------

def level(count: int, capacity: int) -> dict:
    r = count / capacity if capacity else 0
    if r < .4:
        return {"key": "low", "label": "Not busy"}
    if r < .75:
        return {"key": "mid", "label": "Moderately busy"}
    return {"key": "high", "label": "Very busy"}


def fill_sim(conn, now: int):
    """Top up synthetic readings for every area up to `now` (and seed a week on first run)."""
    floor_now = now - now % BUCKET_S
    rows = []
    for area_id, area in AREAS.items():
        last = conn.execute(
            "SELECT MAX(ts) FROM readings WHERE area_id=? AND source='sim'", (area_id,)
        ).fetchone()[0]
        start = (last + BUCKET_S) if last else floor_now - SEED_DAYS * 86400
        start = max(start, floor_now - SEED_DAYS * 86400)
        for ts in range(start, floor_now + 1, BUCKET_S):
            dt = datetime.fromtimestamp(ts, TZ)
            rows.append((area_id, ts, synthetic_count(area, dt), None, "sim"))
    if rows:
        conn.executemany(
            "INSERT INTO readings(area_id, ts, count, avg_conf, source) VALUES (?,?,?,?,?)", rows
        )


def area_state(conn, area_id: str, now: int) -> dict:
    area = AREAS[area_id]
    cap = area["capacity"]

    cam = conn.execute(
        "SELECT count, avg_conf, ts FROM readings WHERE area_id=? AND source='camera' "
        "ORDER BY ts DESC LIMIT 1", (area_id,)
    ).fetchone()
    live = bool(cam and now - cam["ts"] <= LIVE_WINDOW_S)
    if live:
        count = cam["count"]
    else:
        sim = conn.execute(
            "SELECT count FROM readings WHERE area_id=? AND source='sim' ORDER BY ts DESC LIMIT 1",
            (area_id,),
        ).fetchone()
        count = sim["count"] if sim else 0
    count = max(0, min(cap, count))

    # History: 5-minute buckets, camera readings win over synthetic ones.
    since = now - HISTORY_POINTS * BUCKET_S
    rows = conn.execute(
        "SELECT ts, count, source FROM readings WHERE area_id=? AND ts>? ORDER BY ts", (area_id, since)
    ).fetchall()
    buckets = {}
    for r in rows:
        b = (r["ts"] - since) // BUCKET_S
        buckets.setdefault(b, {"camera": [], "sim": []})[r["source"]].append(r["count"])
    history, prev = [], count
    for i in range(HISTORY_POINTS):
        b = buckets.get(i)
        if b and b["camera"]:
            prev = round(mean(b["camera"]))
        elif b and b["sim"]:
            prev = round(mean(b["sim"]))
        history.append(max(0, min(cap, prev)))
    history[-1] = count

    return {
        "id": area_id,
        "name": area["name"],
        "floor": area["floor"],
        "capacity": cap,
        "count": count,
        "percent": round(count / cap * 100),
        "level": level(count, cap),
        "live": live,
        "confidence": round(cam["avg_conf"], 2) if live and cam["avg_conf"] is not None else None,
        "history": history,
        "quietest_later": quietest_later(conn, area_id, now),
    }


def typical_by_hour(conn, area_id: str, now: int) -> list:
    """Average count per local hour for the same weekday over the stored week."""
    today = datetime.fromtimestamp(now, TZ).weekday()
    rows = conn.execute(
        "SELECT ts, count FROM readings WHERE area_id=? AND source='sim' AND ts>?",
        (area_id, now - SEED_DAYS * 86400),
    ).fetchall()
    per_hour = {h: [] for h in range(24)}
    for r in rows:
        dt = datetime.fromtimestamp(r["ts"], TZ)
        if dt.weekday() == today:
            per_hour[dt.hour].append(r["count"])
    return [round(mean(v)) if v else None for _, v in sorted(per_hour.items())]


def quietest_later(conn, area_id: str, now: int):
    """Quietest typical hour between the next hour and 11 PM today."""
    cap = AREAS[area_id]["capacity"]
    hour_now = datetime.fromtimestamp(now, TZ).hour
    typ = typical_by_hour(conn, area_id, now)
    options = [(typ[h], h) for h in range(hour_now + 1, 23) if typ[h] is not None and h >= 8]
    if not options:
        return None
    c, h = min(options)
    label = f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"
    return {"hour": h, "label": label, "typical_percent": round(c / cap * 100)}


# ---------- API ----------

class Reading(BaseModel):
    count: int = Field(ge=0, le=2000)
    avg_conf: float | None = Field(default=None, ge=0, le=1)


@app.on_event("startup")
def startup():
    db.init()
    with db.connect() as conn:
        fill_sim(conn, int(time.time()))


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/campus")
def campus():
    now = int(time.time())
    with db.connect() as conn:
        fill_sim(conn, now)
        buildings = [
            {"id": b["id"], "name": b["name"],
             "areas": [area_state(conn, a["id"], now) for a in b["areas"]]}
            for b in CAMPUS
        ]
    return {"updated": datetime.fromtimestamp(now, TZ).isoformat(), "buildings": buildings}


@app.get("/api/areas")
def list_areas():
    """Flat list for the admin camera picker."""
    return [{"id": a["id"], "name": a["name"], "building": b["name"], "capacity": a["capacity"]}
            for b, a in all_areas()]


@app.get("/api/areas/{area_id}")
def get_area(area_id: str):
    if area_id not in AREAS:
        raise HTTPException(404, "Unknown area")
    now = int(time.time())
    with db.connect() as conn:
        fill_sim(conn, now)
        state = area_state(conn, area_id, now)
        state["typical_by_hour"] = typical_by_hour(conn, area_id, now)
    state["building"] = BUILDING_OF[area_id]["name"]
    return state


@app.post("/api/areas/{area_id}/readings", status_code=201)
def post_reading(area_id: str, reading: Reading):
    if area_id not in AREAS:
        raise HTTPException(404, "Unknown area")
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO readings(area_id, ts, count, avg_conf, source) VALUES (?,?,?,?, 'camera')",
            (area_id, int(time.time()), reading.count, reading.avg_conf),
        )
    return {"ok": True, "area_id": area_id, "count": reading.count}


# ---------- static frontend (mounted last so /api wins) ----------

_ROOT = Path(__file__).resolve().parent.parent
FRONTEND = Path(os.environ.get("QS_FRONTEND", _ROOT / "frontend-samples" / "frontend-samples"))

# Jacob's pages stay untouched: when served from here, each page gets its
# live-data hook script injected just before </body>.
_HOOKS = {"index.html": "live.js", "detect.html": "detect-live.js"}


def _serve_page(name: str) -> HTMLResponse:
    path = FRONTEND / name
    if not path.is_file():
        raise HTTPException(404)
    html = path.read_text(encoding="utf-8")
    tag = f'<script src="{_HOOKS[name]}"></script>'
    if tag not in html:
        i = html.rfind("</body>")
        html = html[:i] + tag + "\n" + html[i:] if i != -1 else html + tag
    return HTMLResponse(html)


@app.get("/", include_in_schema=False)
def index_page():
    return _serve_page("index.html")


@app.get("/index.html", include_in_schema=False)
def index_page_named():
    return _serve_page("index.html")


@app.get("/detect.html", include_in_schema=False)
def detect_page():
    return _serve_page("detect.html")


if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
