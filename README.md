# Xcelerate

Xcelerate helps students find quieter campus spaces using person counts and
occupancy levels. The repository includes a Quiet Spot web dashboard with a
FastAPI/SQLite backend, a YOLO camera monitor, and a standalone YOLO11n webcam
preview.

## Setup

Run commands from the project root. Create a virtual environment and install the
dependencies with PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The commands below use `python`; if your virtual environment is not activated,
replace it with `.\.venv\Scripts\python.exe`.

## Web dashboard

Start the backend, which also serves the browser pages:

```powershell
python -m uvicorn backend.main:app --reload --port 8000
```

- Student dashboard: <http://localhost:8000/>
- Camera/admin page: <http://localhost:8000/detect.html>
- Interactive API documentation: <http://localhost:8000/docs>

To start YOLO detection and the backend together, run:

```powershell
python app.py --serve --area w2 --no-window
```

The camera page displays YOLO's live feed and lets you choose the area it covers.
The Python app sends person counts and average confidence to the backend. Areas
with a camera reading from the last 60 seconds show live data; other areas use
synthetic demo readings. The backend creates `data/quietspot.db` on first startup.

The admin page waits for YOLO when no feed is running. Detection runs in Python;
the browser displays results without loading a detection model or accessing the webcam.

See [BACKEND.md](BACKEND.md) for API details and backend configuration.

## Local webcam person detection

After setup, start the standalone preview:

```powershell
python app.py
```

The app loads pretrained YOLO11n once, opens the default webcam (index `0`), and
detects people in each frame. Red bounding boxes outline people, with confidence labels.
The OpenCV dashboard also displays the current people count, crowd level, and
FPS averaged over the latest 30 frames. FPS measures the preview loop throughput,
including capture and detection, rather than the webcam's advertised frame rate.
Model loading and camera startup are excluded. Counts are
computed independently for each frame; they do not track unique visitors or
accumulate over time.
Only people with confidence of at least `0.5` are displayed; other object classes
are ignored. Press **Q**, **Escape**, or close the window to stop. **Ctrl+C** in the
terminal also stops it. The camera and preview windows are released on exit,
including when startup or frame capture fails.

### Options

| Option | Default | Purpose |
| --- | --- | --- |
| `--camera` | `0` | Webcam index; use `1` to try another camera. |
| `--confidence` | `0.5` | Minimum person detection confidence, from `0` to `1`. |
| `--moderate-threshold` | `5` | Inclusive person count at which the crowd becomes Moderate. |
| `--high-threshold` | `15` | Inclusive person count at which the crowd becomes High. |

Run `python app.py --help` to see the available options. If the camera cannot
open, check the connection, OS camera permissions, and other apps using it.

The webcam requests **1280 x 720 (720p)** capture for a sharper preview. Actual
resolution depends on camera support. Change `CAMERA_WIDTH` and `CAMERA_HEIGHT`
in `config/settings.py` to request a different resolution.

The first run downloads `yolo11n.pt` through Ultralytics and needs internet access.
Later runs use the local file. For offline setup, put downloaded `yolo11n.pt`
weights in the project root before starting. Weights are excluded from Git.
See the [Ultralytics YOLO11 documentation](https://docs.ultralytics.com/models/yolo11/)
and [prediction API](https://docs.ultralytics.com/modes/predict/) for model details.

To change the minimum confidence:

```powershell
python app.py --confidence 0.7
```

Use a value between `0` and `1`. Higher thresholds show fewer, more confident
detections. Defaults live in `config/settings.py`.

Crowd levels use absolute person counts: **Low** for 0-4, **Moderate** for 5-14,
and **High** for 15 or more people. To configure the inclusive lower bounds:

```powershell
python app.py --moderate-threshold 3 --high-threshold 10
```

Thresholds must be integers satisfying `0 < moderate < high`. Set persistent
defaults with `CROWD_MODERATE_THRESHOLD` and `CROWD_HIGH_THRESHOLD` in
`config/settings.py`. These local preview thresholds are independent of the
backend's capacity-based occupancy levels.

This local preview runs independently of the web dashboard unless `--serve` is used. See
[BACKEND.md](BACKEND.md) for the web application setup.

## Windows startup error: WinError 4551

If startup names `torch/lib/c10.dll` and says an Application Control policy
blocked it, Windows prevented PyTorch from loading before YOLO could open its
weights. Downloading `yolo11n.pt` does not fix this error.

The device administrator needs to review the blocked PyTorch binaries in
**Event Viewer > Applications and Services Logs > Microsoft > Windows >
CodeIntegrity > Operational** (event `3077`) and approve the installation under
the device's application-control policy. See Microsoft's
[App Control troubleshooting guide](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/appcontrol-debugging-and-troubleshooting).
An approved development environment is another option if the policy cannot be
changed on this device.

After the installation is allowed, verify it in the same terminal/interpreter
used to launch the app:

```powershell
python -c "import torch; print(torch.__version__)"
python app.py
```

## Phase 2 - Webcam functionality

- [x] Implement `CameraHandler` class
- [x] Connect to default webcam
- [x] Display continuous live footage
- [x] Add proper camera cleanup

## Phase 3 - YOLO person detection

- [x] Load pretrained YOLO11n model
- [x] Detect people in webcam frames
- [x] Draw bounding boxes around people
- [x] Filter detections by confidence

## Phase 4 - Counting and classification

- [x] Implement `PeopleCounter` class
- [x] Count detections in each frame
- [x] Implement `CrowdClassifier` class
- [x] Create configurable crowd thresholds

## Phase 5 - User interface

Days 4-5 · 4/4 complete

- [x] Create `Dashboard` class
- [x] Display annotated live footage
- [x] Show people count and crowd level
- [x] Display FPS

The local dashboard is implemented in `ui/dashboard.py` and starts with
`python app.py`. Press **Q**, **Escape**, or close the window to exit.

## Tests

Run automated filtering, counting, classification, annotation, camera lifecycle,
dashboard FPS, and preview checks without a webcam or model download:

```powershell
python -m unittest discover -s tests -v
```

## Run the full demo (YOLO camera + live student page)

One command starts the backend and the YOLO camera, and publishes the live count for one study area:

```bash
python app.py --serve --area w2 --no-window
```

Then open two browser tabs:

- http://localhost:8000/detect.html — the admin page shows YOLO's live video with boxes, plus its count, confidence and FPS. When YOLO stops, the page waits for a feed to restart.
- http://localhost:8000 — the *Weldon Library · Group study tables* card shows the camera's count with a **● Live camera** badge.

Stop with Ctrl+C in the terminal. Leave out `--no-window` to also get the OpenCV window (which shows `Live -> w2` in green while counts reach the backend).

### Show Demo 1 on Render

Copy the service's HTTPS URL and its `QS_CAMERA_KEY` from Render's **Environment** tab. On the camera laptop, run:

```powershell
python app.py --serve --no-window --cloud "https://xcelerate-sqyz.onrender.com" --cloud-key (Read-Host "Render camera key")
```

`--cloud` defaults to the Demo 1 camera ID (`test`). With `--serve`, it also
starts the bundled Demo 2 video. Use `--demo2 path/to/clip.mp4` for a different
clip or `--no-demo2` to run only the webcam.

Open <http://localhost:8000/detect.html>. Use **Camera view** to switch the
preview and **This camera counts for** to choose an area for that feed. Choose
**Not sending counts** to pause publishing while keeping the preview open.
Area changes apply to both the local dashboard and Render until the app restarts.
The Render home page polls for updates every three seconds and shows Demo 1
online while its latest detection is at most 60 seconds old. Only counts,
confidence and timestamps are published. Keep the camera command running
during the demo.

### Share it with phones (`--public`)

```bash
python app.py --serve --area w2 --no-window --public
```

This prints a public `https://….trycloudflare.com` link and shows its QR code on the admin page. Anyone can open it on their phone, on any network. **Only the student page is public:** the admin page, the video stream and sending counts are blocked for anyone coming through the link, so video never leaves the laptop. The link changes every run and closes when you stop the app.

One-time setup: `winget install Cloudflare.cloudflared` (Mac: `brew install cloudflared`), then open a new terminal.

| Option | What it does |
| --- | --- |
| `--area w2` | Study area this camera covers; publishes the count every 3 s. Omit it to run the camera on its own, as before. |
| `--serve` | Starts the backend in the same process. Without it, run `uvicorn backend.main:app --reload` in another terminal. |
| `--no-window` | Skips the OpenCV window; watch the boxed video on the admin page instead (needs `--serve`). |
| `--public` | Shares the student page at a public https link with a QR code (needs `--serve` and cloudflared). |
| `--list-areas` | Prints every area id (`w1`–`w4`, `t1`, `t2`, `u1`, `u2`, `l1`, `l2`, `m1`) and exits. |
| `--api URL` | Publish to a backend elsewhere, e.g. a teammate's laptop or a hosted URL. |

The count is a rolling median of the last 5 frames (`SMOOTHING_WINDOW` in `config/settings.py`), so a single missed detection doesn't make the live number flicker. Only counts leave the laptop; video frames never do.

Run the new tests with `python -m unittest tests.test_smoother tests.test_publisher tests.test_stream tests.test_public`.
