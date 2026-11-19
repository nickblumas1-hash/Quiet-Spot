# Quiet Spot backend

FastAPI + SQLite service behind the user view (campus map) and the admin page.

```
app.py (camera laptop) -- POST /api/areas/{id}/readings -->  FastAPI  --> SQLite (readings)
  YOLO head counts, every 3 s                                   |
student.html (user view)  <-------- GET /api/campus ------------+
```

## Run it

Normally `python app.py --serve ...` starts it for you (see the README). On its own:

```powershell
python -m pip install -r requirements-web.txt   # website only; requirements.txt also works
python -m uvicorn backend.main:app --reload --port 8000
```

- User view (map): <http://localhost:8000/>
- Admin page: <http://localhost:8000/detect.html>
- API docs: <http://localhost:8000/docs>

On Render, `render.yaml` runs the same server with `requirements-web.txt` (no YOLO or
PyTorch, so deploys are quick) and sets `QS_CAMERA_KEY`.

## How it fits together

- **Pages.** `/` serves `student.html`. `detect.html` (the admin page) gets `detect-live.js`
  injected before `</body>` and `admin-theme.css` in `<head>`. `/index.html` redirects to `/`.
- **Live vs typical.** An area is **live** while it has a camera reading from the last
  60 s. Otherwise it shows synthetic data: on first start the database is seeded with three
  weeks of readings per area (5-minute steps for the last day, 15-minute steps before that),
  built in a background thread so the server answers immediately. It tops itself up as time passes.
- **Busyness.** Each area's count is scored 0-100 against the busiest level seen in the last
  two weeks (95th percentile): Quiet under 40, Moderate under 75, Busy above.
- **Public visitors** (anyone coming through the Cloudflare link or Render) can only read:
  the admin page, the video stream and posting counts are blocked. On Render, the camera
  laptop posts counts with the `X-QS-Key` header matching `QS_CAMERA_KEY`.
- **Privacy:** video never reaches the backend; only counts are stored.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/campus` | Buildings with their areas: `live`, `count`, `busyness`, `level`, `vs_usual`. |
| GET | `/api/areas` | Flat list (id, name, building) for pickers. |
| GET | `/api/areas/{id}` | One area plus `typical_by_hour[24]` for today's weekday. |
| GET | `/api/buildings/{id}/today` | Busyness per hour, 7 AM-11 PM: actual so far, typical later, plus a hint. |
| POST | `/api/areas/{id}/readings` | `{"count": 4, "avg_conf": 0.8, "timestamp": 1790000000}`. `avg_conf` and `timestamp` (Unix seconds) are optional. Render requires the `X-QS-Key` header. |
| GET | `/api/camera` | Admin only: YOLO count, confidence, FPS, area and available feeds (`?feed=1` or `2`). |
| PUT | `/api/camera` | Admin only: change or pause the area a feed counts for. |
| GET | `/api/stream` | Admin only: MJPEG video (`?feed=1` or `2`; `view=original` for the frame without boxes). |
| GET | `/api/share` | Admin only: QR code for the phone link. |
| GET | `/api/health` | `{"ok": true}` |

Files: `backend/main.py` (API), `backend/campus.py` (buildings and floors: edit this to add
places, and add the building's map position to `PLACES` in `student.html`),
`backend/simulate.py` (synthetic data), `backend/db.py` (SQLite). The database lives at
`data/quietspot.db` (override with `QS_DB`); delete it to reseed.

SQLite uses write-ahead logging so dashboard reads can run alongside camera writes.
History is generated outside write transactions and saved in batches of 500 rows;
each batch commits before another seeding request can start. Connections wait up to
10 seconds for a busy writer and roll back failed transactions. The user page waits
for each campus request to finish before scheduling its next poll.
