# Quiet Spot backend

FastAPI + SQLite service that receives YOLO counts from `app.py` and serves the
admin camera monitor (`detect.html`) and student dashboard (`/`).

```
app.py (YOLO) --> POST /api/areas/{id}/readings --> FastAPI --> SQLite
detect.html  <-- GET /api/camera + /api/stream -----|
Student page <-- GET /api/campus -----------------|
```

## Run it

```bash
pip install -r requirements.txt
python app.py --serve --area w2 --no-window
```

- Student view: http://localhost:8000/
- Camera/admin view: http://localhost:8000/detect.html → view YOLO's feed and choose the area it counts for
- API docs: http://localhost:8000/docs

To run the dashboard without detection: `uvicorn backend.main:app --reload --port 8000`.
The admin page waits for a YOLO feed. Use `python app.py --serve --area w2 --no-window --public`
to share the student dashboard with phones while keeping the admin and video local.

## How it fits together

- When the backend serves `index.html` / `detect.html`, it injects `live.js` /
  `detect-live.js` before `</body>`. Open the admin page through the backend.
- `live.js` replaces the page's `tick()` with data from `GET /api/campus` (every 3 s)
  and adds a "● Live camera" badge plus a "Usually quieter around…" hint to the cards.
- `detect-live.js` displays YOLO video and polls `/api/camera` for counts and stats.
  It lets the local admin switch feeds or change their area using `PUT /api/camera`.
  The Python app publishes readings; the browser performs no detection.
- An area is **live** while it has a camera reading from the last 60 s; otherwise it
  shows synthetic data.
- **Synthetic history:** on first run the DB is seeded with a week of 5-minute readings per
  area (daily curve with lunch/afternoon peak + evening bump, quieter weekends). It tops
  itself up as time passes, so non-camera areas keep moving during the demo.
- **Privacy:** the admin receives live video from the local Python app. Only
  counts, confidence and timestamps are published to the cloud; video is not stored.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/campus` | Buildings → areas, same shape as `CAMPUS` in index.html, plus `live`, `level`, `percent`, `history[24]`, `quietest_later` |
| GET | `/api/areas` | Flat list (id, name, building, capacity) for pickers |
| GET | `/api/areas/{id}` | One area + `typical_by_hour[24]` for today's weekday |
| POST | `/api/areas/{id}/readings` | Camera ID in the path (`test` for Demo 1), with `count`, `timestamp` (Unix seconds), and optional `avg_conf` in JSON. Render requires the `X-QS-Key` header. Older clients without a timestamp use the server's clock. |
| GET | `/api/health` | `{"ok": true}` |
| GET | `/api/camera` | YOLO count, confidence, FPS, area and available feeds; optional `feed` query parameter |
| PUT | `/api/camera` | Change or pause the selected feed's area; local admin only |
| GET | `/api/stream` | Local YOLO MJPEG video; optional `feed` and `view=original` query parameters |

Files: `backend/main.py` (API), `backend/campus.py` (buildings/areas — edit this to add
spots), `backend/simulate.py` (synthetic data), `backend/db.py` (SQLite). The database
lives at `data/quietspot.db` (override with `QS_DB`). Delete it to reseed.
