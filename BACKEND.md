# Quiet Spot backend

FastAPI + SQLite service that connects the camera page (`detect.html`) to the
student page (`index.html`).

```
detect.html ── POST /api/areas/{id}/readings ──▶  FastAPI  ──▶ SQLite (readings)
 (TF.js people count, in-browser)                   │
index.html  ◀────────── GET /api/campus ────────────┘
```

## Run it

```bash
pip install -r requirements-backend.txt
uvicorn backend.main:app --reload --port 8000
```

- Student view: http://localhost:8000/
- Camera/admin view: http://localhost:8000/detect.html → pick the area the camera covers in the bottom-right panel, start the camera
- API docs: http://localhost:8000/docs

To test from a phone on the same Wi-Fi: `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
and open `http://<laptop-ip>:8000`. (Browsers only allow camera access over
https or localhost, so run the camera page on the laptop itself.)

## How it fits together

- **No edits to the HTML pages.** When the backend serves `index.html` / `detect.html`,
  it injects `live.js` / `detect-live.js` before `</body>`. Opened directly from disk,
  the pages still run on their built-in sample data.
- `live.js` replaces the page's `tick()` with data from `GET /api/campus` (every 3 s)
  and adds a "● Live camera" badge plus a "Usually quieter around…" hint to the cards.
- `detect-live.js` wraps `report()` and posts `{count, avg_conf}` every 3 s for the
  selected area. It also sets the room capacity to the area's capacity.
- An area is **live** while it has a camera reading from the last 60 s; otherwise it
  shows synthetic data.
- **Synthetic history:** on first run the DB is seeded with a week of 5-minute readings per
  area (daily curve with lunch/afternoon peak + evening bump, quieter weekends). It tops
  itself up as time passes, so non-camera areas keep moving during the demo.
- **Privacy:** frames never leave the browser; only counts are stored.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/campus` | Buildings → areas, same shape as `CAMPUS` in index.html, plus `live`, `level`, `percent`, `history[24]`, `quietest_later` |
| GET | `/api/areas` | Flat list (id, name, building, capacity) for pickers |
| GET | `/api/areas/{id}` | One area + `typical_by_hour[24]` for today's weekday |
| POST | `/api/areas/{id}/readings` | Camera ID in the path (`test` for Demo 1), with `count`, `timestamp` (Unix seconds), and optional `avg_conf` in JSON. Render requires the `X-QS-Key` header. Older clients without a timestamp use the server's clock. |
| GET | `/api/health` | `{"ok": true}` |

Files: `backend/main.py` (API), `backend/campus.py` (buildings/areas — edit this to add
spots), `backend/simulate.py` (synthetic data), `backend/db.py` (SQLite). The database
lives at `data/quietspot.db` (override with `QS_DB`). Delete it to reseed.
