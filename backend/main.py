"""Quiet Spot API.

Run from the repo root:
    uvicorn backend.main:app --reload --port 8000
Then open http://localhost:8000 (student view) and /detect.html (camera/admin).
"""
import os
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from .campus import CAMPUS, all_areas, is_test
from .simulate import SLOT_MIN, synthetic_count

try:
    # Filled by app.py's YOLO loop when it runs this backend with --serve.
    from utils import frame_buffer as _frames
    from utils.frame_buffer import latest as camera_frames
except ImportError:  # Backend started from somewhere utils/ isn't importable.
    camera_frames = None
    _frames = None

try:
    from utils import tunnel  # Holds the public link when app.py runs with --public.
except ImportError:
    tunnel = None

TZ = ZoneInfo("America/Toronto")
LIVE_WINDOW_S = 60          # a camera reading this recent makes an area "live"
CAMERA_CLOCK_SKEW_S = 10    # tolerate a laptop clock running slightly ahead
HISTORY_POINTS = 24         # sparkline length the frontend expects
BUCKET_S = SLOT_MIN * 60    # 5-minute buckets
SEED_DAYS = 21              # synthetic history: three of each weekday for "usual" levels
PEAK_DAYS = 14              # busyness compares to the busiest level seen in this window
PEAK_PERCENTILE = 0.95      # "busiest" ignores the top 5% so one odd spike doesn't set the scale
USUAL_BAND = 0.15           # within ±15% of the usual level counts as "about usual"
CACHE_S = 60

AREAS = {a["id"]: a for _, a in all_areas()}
BUILDING_OF = {a["id"]: b for b, a in all_areas()}

app = FastAPI(title="Quiet Spot API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---------- public link lockdown ----------
# Requests through the Cloudflare tunnel always carry these headers (Cloudflare adds
# them at its edge); the laptop's own browser never does. Public visitors get the
# student page and its read-only data, never the admin page, video or write access.
_TUNNEL_HEADERS = ("cf-connecting-ip", "cf-ray", "x-forwarded-for")
_ADMIN_ONLY_PATHS = {
    "/detect.html", "/detect-live.js", "/api/stream", "/api/camera", "/api/share",
    "/docs", "/redoc", "/openapi.json", "/admin-theme.css",
}


# On a public host (Render), only the camera laptop may post counts: it sends this
# shared secret in an X-QS-Key header. Unset (the laptop's own backend) = no check.
CAMERA_KEY = os.environ.get("QS_CAMERA_KEY") or None
ON_RENDER = os.environ.get("RENDER") == "true"
_READINGS_PATH = re.compile(r"^/api/areas/[\w-]+/readings$")


def has_camera_key(request: Request) -> bool:
    return CAMERA_KEY is not None and request.headers.get("x-qs-key") == CAMERA_KEY


def is_public_request(request: Request) -> bool:
    return ON_RENDER or any(header in request.headers for header in _TUNNEL_HEADERS)


@app.middleware("http")
async def keep_admin_private(request: Request, call_next):
    if is_public_request(request):
        path = request.url.path.lower().rstrip("/") or "/"  # Windows file names ignore case
        camera_post = request.method == "POST" and _READINGS_PATH.match(path) and has_camera_key(request)
        if (request.method not in ("GET", "HEAD") and not camera_post) or path in _ADMIN_ONLY_PATHS:
            return JSONResponse(
                {"detail": "The admin view is only available on the camera laptop."}, status_code=403
            )
    return await call_next(request)


# ---------- helpers ----------

def level(score) -> dict:
    """Words for a busyness score (0-100)."""
    if score is None:
        return {"key": "off", "label": "Camera offline"}
    if score < 40:
        return {"key": "low", "label": "Quiet"}
    if score < 75:
        return {"key": "mid", "label": "Moderate"}
    return {"key": "high", "label": "Busy"}


_cache = {}


def _cached(key, now, compute):
    """Recompute slow history queries at most once a minute per area (and per database)."""
    key = (str(db.DB_PATH), *key)
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_S:
        return hit[1]
    value = compute()
    _cache[key] = (now, value)
    return value


def busiest_level(conn, area_id: str, now: int) -> float:
    """How many people counts as 'as busy as it gets' for this spot, learned from its history."""
    def compute():
        counts = [r[0] for r in conn.execute(
            "SELECT count FROM readings WHERE area_id=? AND ts>? ORDER BY count",
            (area_id, now - PEAK_DAYS * 86400),
        )]
        learned = counts[min(len(counts) - 1, int(len(counts) * PEAK_PERCENTILE))] if counts else 0
        area = AREAS[area_id]
        # A new test camera has no history: use its seed until it has seen busier.
        floor_level = area["capacity"] if is_test(area) else 1
        return max(learned, floor_level)
    return _cached(("peak", area_id), now, compute)


def busyness(conn, area_id: str, count: int, now: int) -> int:
    """0-100: this spot right now compared to the busiest it usually gets."""
    return min(100, round(100 * count / busiest_level(conn, area_id, now)))


def usual_count(conn, area_id: str, now: int):
    """Typical count for this spot at this hour on this weekday, from earlier days."""
    dt = datetime.fromtimestamp(now, TZ)
    def compute():
        day_start = int(dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        rows = conn.execute(
            "SELECT ts, count FROM readings WHERE area_id=? AND ts>? AND ts<?",
            (area_id, now - SEED_DAYS * 86400, day_start),
        ).fetchall()
        same = [c for ts, c in rows
                if (t := datetime.fromtimestamp(ts, TZ)).weekday() == dt.weekday() and t.hour == dt.hour]
        return mean(same) if same else None
    return _cached(("usual", area_id, dt.weekday(), dt.hour), now, compute)


def compared_to_usual(conn, area_id: str, count: int, now: int):
    typical = usual_count(conn, area_id, now)
    if typical is None or typical < 2:
        return None
    ratio = count / typical
    if ratio < 1 - USUAL_BAND:
        return "Quieter than usual"
    if ratio > 1 + USUAL_BAND:
        return "Busier than usual"
    return "About usual"


_sim_lock = threading.Lock()
OLD_HISTORY_STEP = 3  # history older than a day is seeded every 15 min instead of 5: 3x faster first start
SIM_BATCH_SIZE = 500  # Release the SQLite writer between small history batches.


def fill_sim(conn, now: int):
    """Top up history, committing it before releasing the seeder lock.

    Call before other work on this connection: each batch is its own transaction,
    so no history write lock stays held while a request computes its response.
    """
    with _sim_lock:
        floor_now = now - now % BUCKET_S
        recent = floor_now - 86400
        for area_id, area in AREAS.items():
            if is_test(area):
                continue  # Only a real camera ever reports for a test area.
            last = conn.execute(
                "SELECT MAX(ts) FROM readings WHERE area_id=? AND source='sim'", (area_id,)
            ).fetchone()[0]
            start = (last + BUCKET_S) if last else floor_now - SEED_DAYS * 86400
            start = max(start, floor_now - SEED_DAYS * 86400)
            ts = start
            # Generate an area's data before starting a write transaction, leaving
            # the database available to camera posts during the expensive work.
            rows = []
            while ts <= floor_now:
                dt = datetime.fromtimestamp(ts, TZ)
                rows.append((area_id, ts, synthetic_count(area, dt), None, "sim"))
                ts += BUCKET_S if ts >= recent else BUCKET_S * OLD_HISTORY_STEP
            for offset in range(0, len(rows), SIM_BATCH_SIZE):
                conn.executemany(
                    "INSERT INTO readings(area_id, ts, count, avg_conf, source) VALUES (?,?,?,?,?)",
                    rows[offset:offset + SIM_BATCH_SIZE],
                )
                # The next seeder must see these rows. Previously this commit
                # happened after _sim_lock was released (and after response reads).
                conn.commit()


def area_state(conn, area_id: str, now: int) -> dict:
    area = AREAS[area_id]
    cap = area["capacity"]

    cam = conn.execute(
        "SELECT count, avg_conf, ts FROM readings WHERE area_id=? AND source='camera' "
        "ORDER BY ts DESC, id DESC LIMIT 1", (area_id,)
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
    count = max(0, min(cap, count)) if not is_test(area) else max(0, count)
    offline = is_test(area) and not live
    score = None if offline else busyness(conn, area_id, count, now)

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
        history.append(max(0, min(cap, prev)) if not is_test(area) else max(0, prev))
    history[-1] = count

    return {
        "id": area_id,
        "name": area["name"],
        "floor": area["floor"],
        "kind": area.get("kind", "study"),
        "capacity": cap,
        "count": count,
        "percent": round(count / cap * 100),
        "busyness": score,
        "level": level(score),
        "vs_usual": None if offline else compared_to_usual(conn, area_id, count, now),
        "live": live,
        "confidence": round(cam["avg_conf"], 2) if live and cam["avg_conf"] is not None else None,
        "history": history,
        "quietest_later": quietest_later(conn, area_id, now),
    }


def typical_by_hour(conn, area_id: str, now: int) -> list:
    """Average count per local hour for the same weekday over the stored weeks."""
    today = datetime.fromtimestamp(now, TZ).weekday()
    def compute():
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
    # Cached: the typical day only changes when the weekday does.
    return _cached(("typical", area_id, today), now, compute)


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
    timestamp: int | None = Field(default=None, ge=1, strict=True, description="Unix seconds at detection")


@app.on_event("startup")
def startup():
    db.init()

    # Seed the synthetic history in the background so the server answers (and a host
    # like Render sees it as up) right away; pages that need the data wait for it.
    def seed():
        with db.connect() as conn:
            fill_sim(conn, int(time.time()))

    threading.Thread(target=seed, name="seed-history", daemon=True).start()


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
    return [{"id": a["id"], "name": a["name"], "building": b["name"], "capacity": a["capacity"],
             "kind": a.get("kind", "study")}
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


FORECAST_HOURS = range(7, 24)  # 7 AM to 11 PM


def _hour_label(h: int) -> str:
    return f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"


def building_today(conn, building: dict, now: int) -> dict:
    """Busyness per hour for a building today: what happened so far, typical for the rest."""
    dt = datetime.fromtimestamp(now, TZ)
    day_start = int(dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    hours = []
    for h in FORECAST_HOURS:
        when = "past" if h < dt.hour else "now" if h == dt.hour else "future"
        scores = []
        for area in building["areas"]:
            aid = area["id"]
            if when == "now":
                scores.append(area_state(conn, aid, now)["busyness"])
                continue
            if when == "past":
                start = day_start + h * 3600
                row = conn.execute(
                    "SELECT AVG(count) FROM readings WHERE area_id=? AND ts>=? AND ts<?",
                    (aid, start, start + 3600),
                ).fetchone()[0]
                count = row
            else:
                count = typical_by_hour(conn, aid, now)[h]
            scores.append(None if count is None else busyness(conn, aid, round(count), now))
        known = [x for x in scores if x is not None]
        avg = round(mean(known)) if known else None
        hours.append({"hour": h, "label": _hour_label(h), "when": when,
                      "busyness": avg, "level": level(avg)})
    later = [x for x in hours if x["when"] == "future" and x["busyness"] is not None]
    hint = None
    if later:
        quiet = next((x for x in later if x["busyness"] < 40), None)
        if quiet:
            hint = f"Usually quiet from {quiet['label'].lower()}"
        else:
            best = min(later, key=lambda x: x["busyness"])
            hint = f"Usually quietest later at {best['label'].lower()} ({best['busyness']}% busy)"
    return {"id": building["id"], "name": building["name"], "hours": hours, "hint": hint}


@app.get("/api/buildings/{building_id}/today")
def get_building_today(building_id: str):
    building = next((b for b in CAMPUS if b["id"] == building_id), None)
    if building is None:
        raise HTTPException(404, "Unknown building")
    now = int(time.time())
    with db.connect() as conn:
        fill_sim(conn, now)
        return building_today(conn, building, now)


@app.post("/api/areas/{area_id}/readings", status_code=201)
def post_reading(area_id: str, reading: Reading, request: Request):
    if CAMERA_KEY is not None and not has_camera_key(request):
        raise HTTPException(403, "Wrong or missing camera key")
    if area_id not in AREAS:
        raise HTTPException(404, "Unknown area")
    now = int(time.time())
    timestamp = now if reading.timestamp is None else reading.timestamp
    if timestamp > now + CAMERA_CLOCK_SKEW_S:
        raise HTTPException(422, "Camera timestamp is ahead of the server clock")
    timestamp = min(timestamp, now)
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO readings(area_id, ts, count, avg_conf, source) VALUES (?,?,?,?, 'camera')",
            (area_id, timestamp, reading.count, reading.avg_conf),
        )
    return {"ok": True, "area_id": area_id, "count": reading.count}


def _feed(name: str):
    return _frames.for_feed(name) if _frames is not None else None


class CameraArea(BaseModel):
    area_id: str | None


@app.put("/api/camera")
def set_camera_area(selection: CameraArea, request: Request, feed: str = "1"):
    origin = request.headers.get("origin")
    local_origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.url.hostname not in {"localhost", "127.0.0.1", "::1"} or (origin and origin != local_origin):
        raise HTTPException(403, "Change camera areas from the local Admin page")
    if selection.area_id is not None and selection.area_id not in AREAS:
        raise HTTPException(404, "Unknown area")
    buffer = _feed(feed)
    if buffer is None or not buffer.set_area(selection.area_id):
        raise HTTPException(409, "This camera feed is not running")
    return {"area_id": selection.area_id}


@app.get("/api/camera")
def camera_status(feed: str = "1"):
    """Live YOLO stats for the admin page: count, confidence, crowd level, area, fps."""
    buffer = _feed(feed)
    if buffer is None:
        return {"active": False, "feeds": []}
    stats = buffer.snapshot()
    stats["feed"] = feed
    # Which feeds are running, so the admin page can offer a Demo 1 / Demo 2 switch.
    stats["feeds"] = [name for name, b in _frames.feeds.items() if b.is_active()]
    area_id = stats.get("area_id")
    if stats["active"] and area_id in AREAS:
        # Same busyness scale the student page shows, so both views agree.
        now = int(time.time())
        with db.connect() as conn:
            state = area_state(conn, area_id, now)
            stats["area"] = {
                "name": state["name"], "building": BUILDING_OF[area_id]["name"],
                "busyness": state["busyness"], "level": state["level"],
                "busiest": busiest_level(conn, area_id, now), "live": state["live"],
            }
    return stats


@app.get("/api/share")
def share_link():
    """The public link and a QR code for it, shown on the admin page while --public is on."""
    url = tunnel.public_url if tunnel is not None else None
    qr_svg = None
    if url:
        try:
            import segno

            qr_svg = segno.make(url, error="m").svg_inline(scale=6, border=2, dark="#111", light="#fff", omitsize=True)
        except ImportError:
            pass  # The admin page still shows the link as text.
    return {"url": url, "qr_svg": qr_svg}


@app.get("/api/stream")
def camera_stream(feed: str = "1", view: Literal["processed", "original"] = "processed"):
    """Serve either view of a YOLO feed as MJPEG for the local Admin page."""
    buffer = _feed(feed)
    if buffer is None or not buffer.is_active():
        raise HTTPException(503, "No YOLO camera running. Start one with: python app.py --serve --area test")

    def frames():
        seq = 0
        while True:
            item = buffer.wait_for_frame(seq, timeout=5, original=view == "original")
            if item is None:
                return  # Camera stopped; end the stream so the page can fall back.
            seq, jpeg = item
            yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                   + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")

    return StreamingResponse(
        frames(), media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )


# ---------- static frontend (mounted last so /api wins) ----------

_ROOT = Path(__file__).resolve().parent.parent
FRONTEND = Path(os.environ.get("QS_FRONTEND", _ROOT / "frontend-samples"))

# Pages: student.html is the user view (map). detect.html is Jacob's admin page; when
# served from here it gets its live-data hook script injected just before </body>.
_HOOKS = {"detect.html": "detect-live.js", "student.html": None}

# Added to the admin page's <head>: smooth cross-fades between pages (browsers that
# support it; others just navigate normally) and the typeface the admin restyle uses.
_HEAD_EXTRAS = {
    "detect.html": (
        "<style>@view-transition{navigation:auto}"
        "#qs-yolo{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#000}"
        "body.qs-yolo #empty{display:none!important}</style>"
        '<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900'
        '&display=swap" rel="stylesheet">'
    ),
}

_VIEW_TOGGLE = re.compile(r'<nav class="views-nav".*?</nav>', re.DOTALL)


def _serve_page(name: str, request: Request) -> HTMLResponse:
    path = FRONTEND / name
    if not path.is_file():
        raise HTTPException(404)
    html = path.read_text(encoding="utf-8")
    hook = _HOOKS[name]
    if hook:
        # Stamp the hook with its last-modified time so browsers fetch it again after
        # every change instead of running a stale cached copy.
        hook_path = FRONTEND / hook
        version = int(hook_path.stat().st_mtime) if hook_path.is_file() else 0
        tag = f'<script src="{hook}?v={version}"></script>'
        if f'src="{hook}' not in html:
            i = html.rfind("</body>")
            html = html[:i] + tag + "\n" + html[i:] if i != -1 else html + tag
    if name == "detect.html":
        # Same labels as the user page's switch from the very first paint.
        html = html.replace(">Student view</a>", ">User view</a>", 1)
        html = html.replace('href="index.html">', 'href="/">', 1)
        html = html.replace(">Admin · Camera monitor</a>", ">Admin</a>", 1)
    if name == "detect.html" and camera_frames is not None and camera_frames.is_active():
        # Send the active YOLO video and status in the initial HTML to avoid a waiting flash.
        html = html.replace("<body>", '<body class="qs-yolo">', 1)
        html = html.replace("Waiting for YOLO", "Camera live", 1)
        stage = '<div class="stage" id="procStage">'
        html = html.replace(stage, stage + '<img id="qs-yolo" data-feed="1" src="/api/stream" '
                            'alt="YOLO11n live view with a box around each detected person">', 1)
    extras = _HEAD_EXTRAS.get(name)
    if name == "detect.html":
        theme = FRONTEND / "admin-theme.css"
        if theme.is_file():
            extras += f'<link rel="stylesheet" href="admin-theme.css?v={int(theme.stat().st_mtime)}">'
    if extras and "</head>" in html:
        html = html.replace("</head>", extras + "</head>", 1)
    if is_public_request(request):
        # Phones on the public link never see the Student/Admin toggle.
        html = _VIEW_TOGGLE.sub("", html)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def home_page(request: Request):
    """The user view: the campus map."""
    return _serve_page("student.html", request)


@app.get("/student.html", include_in_schema=False)
def student_page(request: Request):
    return _serve_page("student.html", request)


@app.get("/index.html", include_in_schema=False)
def old_index_page():
    """The pre-redesign page was retired; old links land on the map."""
    return RedirectResponse("/", status_code=301)


@app.get("/detect.html", include_in_schema=False)
def detect_page(request: Request):
    return _serve_page("detect.html", request)


if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
