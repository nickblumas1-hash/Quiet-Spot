# Quiet Spot (Xcelerate) — Backend Setup & Handoff

_Nick · Nov 15, 2026_

> Historical handoff for the original browser detection prototype. The app now
> uses Python YOLO11n for all detection, and the admin page displays its results.
> See [README.md](README.md) and [BACKEND.md](BACKEND.md) for current setup and behavior.

## TL;DR

The backend is built, pushed and tested end to end: the camera page now feeds live head counts to the student page through a FastAPI server.

- **Where:** this branch (`backend`), branched off `frontend-samples`. Jacob's `index.html` and `detect.html` are unchanged.
- **Tested:** on Windows (Python 3.12) with the real pages. Areas load live, and a count sent from `detect.html` shows up as a live card on `index.html` within 3 s.
- **Not yet tested:** a real webcam feeding the count. It goes through the same `report()` call, so it should just work.
- **Split from here:** Jacob owns computer vision; Nick owns backend, data and deployment.

## Run it locally

You need Python 3.10+ and git. Setup takes about 5 minutes; after that it's one command.

**Windows (PowerShell)**

```powershell
cd ~\Documents
git clone https://github.com/JacobTran21/Xcelerate.git
cd Xcelerate
git checkout backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-backend.txt
uvicorn backend.main:app --reload
```

**Mac / Linux**

```bash
git clone https://github.com/JacobTran21/Xcelerate.git
cd Xcelerate && git checkout backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-backend.txt
uvicorn backend.main:app --reload
```

Wait for `Application startup complete`, then open:

| Page | URL |
| --- | --- |
| Student view | http://localhost:8000 |
| Camera / admin view | http://localhost:8000/detect.html |
| API docs (try every endpoint) | http://localhost:8000/docs |

Already cloned? `git pull` on `backend`, re-run `pip install -r requirements-backend.txt`, then start the server.

## Test checklist

All five passing means the full pipeline works on your machine.

- [ ] `localhost:8000/docs` → **GET /api/campus** → Try it out → Execute returns JSON with 5 buildings and 11 areas.
- [ ] `localhost:8000` → header reads **"Live · Updated…"** and numbers shift every few seconds.
- [ ] `localhost:8000/detect.html` → bottom-right panel lists every area; pick **Weldon Library · Group study tables**, start the webcam, panel shows **"Sent 1 person · [time]"**.
- [ ] Back on `localhost:8000` → that card shows your count (e.g. 1/90) with a pulsing **● Live camera** badge.
- [ ] Stop the webcam, wait ~60 s → badge disappears and the card returns to simulated numbers.

## How it works

One FastAPI server sits between the two pages and a SQLite database. Areas without a camera are filled by a simulator so the demo always looks alive. Only counts leave the browser; video frames never do.

```mermaid
flowchart LR
    CAM["<b>Camera page</b><br/>detect.html (TF.js count)<br/>sends count every 3 s"] -- POST --> API
    API["<b>FastAPI server</b><br/>backend/main.py<br/>serves both pages + adds hook scripts<br/>area is live if a camera reported in the last 60 s"] -- GET --> STU["<b>Student page</b><br/>index.html + live.js<br/>pulls campus every 3 s"]
    API <-- store --> DB[("<b>SQLite readings</b><br/>data/quietspot.db<br/>camera + simulated rows")]
    SIM["<b>Simulator</b><br/>backend/simulate.py<br/>a week of realistic data"] -- seeds history --> DB
```

The HTML pages are never edited: when the server serves them, it adds `detect-live.js` or `live.js` before `</body>`. Opened straight from disk, they still run on their built-in sample data.

| File | What it does |
| --- | --- |
| `backend/main.py` | API endpoints, live-vs-simulated logic, serves the pages |
| `backend/campus.py` | Buildings, areas and capacities — edit here to add or rename spots |
| `backend/simulate.py` | Daily occupancy curve: lunch/afternoon peak, evening bump, quieter weekends |
| `backend/db.py` | SQLite setup; one `readings` table |
| `frontend-samples/live.js` | Student page: pulls `/api/campus`, adds live badge and "quieter around" hint |
| `frontend-samples/detect-live.js` | Camera page: area picker, sends `{count, avg_conf}` |

| Endpoint | Purpose |
| --- | --- |
| `GET /api/campus` | Buildings → areas with count, capacity, level, live flag, 24-point history, quietest hour later today |
| `GET /api/areas` | Flat list for the camera page's picker |
| `GET /api/areas/{id}` | One area plus its typical count for each hour |
| `POST /api/areas/{id}/readings` | `{"count": 12, "avg_conf": 0.81}` from a camera |

## Computer vision (Jacob)

Change detection however you like; the backend only needs three things to stay true in `detect.html`.

| Keep this | Why |
| --- | --- |
| A global function named `report(people)` that runs after each processed frame | `detect-live.js` wraps it to send counts. Rename it and nothing gets sent. |
| `people` = an array with one entry per counted person, each with a `score` (0–1) | Count = `people.length`; average `score` is stored as confidence. Filter out low-confidence detections before calling `report`. |
| A top-level `let capacity` | The area picker sets it to the chosen area's capacity so the busy-level bar matches the student view. |

Anything else (model, thresholds, drawing, UI) is yours. Ideas worth trying, roughly by payoff for Friday:

1. **Smooth the count:** report the median of the last ~5 frames so one missed detection doesn't flicker the number.
2. **Zone counting:** let the admin draw a rectangle and only count people whose box centre is inside it (ignores the hallway behind the tables).
3. **Seat occupancy:** count chairs as well as people (COCO-SSD already detects `chair`) to show "12 of 20 seats taken".
4. **Model upgrade:** swap COCO-SSD for a YOLO model (e.g. via ONNX Runtime Web) for better accuracy on crowded, far-away scenes — a good "what's next" slide even if it doesn't ship.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `No time zone found with key America/Toronto` | `pip install tzdata` (Windows has no built-in time zone data; now in `requirements-backend.txt`). |
| PowerShell: "running scripts is disabled" on activate | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again. |
| "Address already in use" | Something else is on port 8000: `uvicorn backend.main:app --reload --port 8001` and use `localhost:8001`. |
| Header says "Offline demo" | The server isn't running, or the page was opened as a file. Open it via `localhost:8000`, not by double-clicking the HTML. |
| Camera panel says "Send failed" | Server stopped or crashed; check the terminal for an error. |
| Webcam won't start on another device | Browsers only allow cameras on `localhost` or https; run the camera page on the laptop running the server. |
| Want fresh simulated history | Stop the server, delete the `data/` folder, start again. |

## Plan to Friday

The pipeline works today; the rest of the week is polish, a pitch and a fallback.

- [ ] **Mon — Jacob:** run the test checklist on your machine, including a real webcam.
- [ ] **Mon/Tue — both:** merge `backend` into `main` via a pull request; decide whether to delete the empty Python skeleton on `main`.
- [ ] **Tue/Wed — Jacob:** detection improvements (smoothing, zone counting).
- [ ] **Wed — Nick:** deploy to a public URL (Render or Railway) so judges can open it on their phones.
- [ ] **Thu — both:** 4–5 slide pitch: problem, live demo, how it works, privacy, what's next.
- [ ] **Thu — Nick:** record a 60-second backup demo video in case the webcam or Wi-Fi fails on stage.

## Open questions to decide together

- [ ] Which real spots do we demo? The 11 areas and capacities are placeholders — swap in ones judges will recognise.
- [ ] One laptop as "the camera" on stage, or a phone pointed at the audience via the hosted URL?
- [ ] Name: Xcelerate or Quiet Spot on the slides?
- [ ] Story for the "what's next" slide: predictions ("Weldon will be full by 2 PM"), more buildings, partnering with Western Libraries for real camera access.
- [ ] Any judging criteria or sponsor tracks we should tailor the pitch to?
