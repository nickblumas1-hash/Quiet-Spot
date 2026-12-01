# Running Quiet Spot (full guide)

**Explore campus study spaces with camera readings and clearly labeled simulated occupancy.**

Quiet Spot uses computer vision to count people in study areas and shows the result on a
campus map of Western. Each building shows a **% busy** score (green Quiet, orange
Moderate, red Busy). Tap a building to see its floors and today's busyness hour by hour.

```
Camera laptop                                   Anyone's phone
webcam / clip -> YOLO11n -> head count  --->  backend (FastAPI)  --->  user view: campus map
                (counting zones, smoothing)    stores counts only       % busy, floors, today's hours
```

- **Private by design.** The public cloud receives counts, detection timestamps and
  optional confidence, with no footage or personal identities. Original and annotated
  video are available through the local administrative stream.
- **Demonstration feeds.** *Demo 1* normally uses the laptop webcam. *Demo 2* is a looping
  prerecorded library clip (`demo_videos/library.mp4`), not live campus activity.
- **Other buildings** show explicitly simulated levels until a camera reports. Mixed
  camera/simulated averages are labeled. A reporting feed may use live or prerecorded
  input: the current API cannot distinguish them. Hourly typical values are simulated,
  not validated forecasts; configured capacities are not audited seating inventories.

## V2 implementation scope

The initial integration adds configurable YOLO26 support and repository documentation;
`yolo11n.pt` remains the default. The required future map is **Option A: a stylized,
interactive purple 3D campus**, preserving the existing left map/right building panel.
The current layout remains in place. Tracking, PostgreSQL, 3D implementation and machine
learning wait for review of this initial increment.

- [Development roadmap and audit](DEVELOPMENT_ROADMAP.md)
- [Functional requirements](FUNCTIONAL_REQUIREMENTS.md) and [non-functional requirements](NON_FUNCTIONAL_REQUIREMENTS.md)
- [Existing architecture and proposed Phase 3 components/layout/navigation](ARCHITECTURE.md)
- [Initial implementation and validation report](INITIAL_IMPLEMENTATION_REPORT.md)

## Setup

From the project root, in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the virtual environment isn't activated, use `.\.venv\Scripts\python.exe` wherever this
README says `python`. The first run downloads `yolo11n.pt` (needs internet); it's kept out
of Git.

The local requirements now require Ultralytics **8.4.0 or newer**, the release that
introduced YOLO26 ([official release](https://github.com/ultralytics/ultralytics/releases/tag/v8.4.0)).
Run `python -m pip install -r requirements.txt` in an existing environment to resolve
that minimum. Keep PyTorch and Torchvision wheels compatible with each other and your
CPU/CUDA installation; do not replace a working CUDA build with a CPU wheel accidentally.
See the official [PyTorch selector](https://pytorch.org/get-started/locally/).

Choose weights without changing the camera or publishing workflow:

```powershell
python app.py --model yolo26n.pt --device auto
python app.py --model yolo26n.pt --device cpu
python app.py --model yolo26s.pt --device cuda --confidence 0.6 --imgsz 640
python app.py --model yolo11n.pt --device cpu
```

`yolo11s.pt` and custom local weight paths also work through `--model`. Official names
download on first use if missing; for offline use, supply trusted weights at a local
path. Initialization errors explain missing weights, outdated Ultralytics and blocked
Windows runtimes. Startup logs show model, requested/resolved device, confidence,
image size and IoU. YOLO26 end-to-end inference may bypass NMS, so `--iou` may not alter
its head's behavior; the application's duplicate suppression is still applied. See
the [official YOLO26 documentation](https://docs.ultralytics.com/models/yolo26/).

For NVIDIA acceleration (including an RTX 3070 Ti), install a CUDA-enabled PyTorch
build into the **same virtual environment**, using the command from the official
[PyTorch installation selector](https://pytorch.org/get-started/locally/). Choose your OS,
Pip, Python and a CUDA build supported by your driver. A CPU-only PyTorch build cannot
use the GPU. Check the installation with:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print('CUDA available:', torch.cuda.is_available()); print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

QuiteSpot defaults to `--device auto`: it checks `torch.cuda.is_available()` and passes
`device="cuda:0"` to YOLO when available, or `device="cpu"` otherwise. The chosen device
is printed at startup. An unavailable requested GPU, or a CUDA inference failure such
as GPU memory exhaustion, switches that detector to CPU. Inference is retried once
with a fresh CPU model, and later frames stay on CPU. Errors unrelated to CUDA are
reported normally. `--device cpu` forces CPU inference.

For the phone link, install Cloudflare's tunnel once: `winget install Cloudflare.cloudflared`
(Mac: `brew install cloudflared`), then open a new terminal.

## Run the demo

### A. On the laptop, with a phone link

```powershell
python app.py --serve --area test --no-window --public --demo2 demo_videos\library.mp4
```

- User view (map): <http://localhost:8000>
- Admin: <http://localhost:8000/detect.html>. Live video with boxes, a **Camera view** switch for
  Demo 1 / Demo 2, **This camera counts for** (pick an area, or *Not sending counts* to pause),
  and the phone QR code. Area changes also apply to Render until the app restarts. With no
  camera running the page says *Waiting for YOLO*; detection runs in Python, not the browser.
- Phones: scan the QR code on the admin page. The `trycloudflare.com` link changes every run.

### B. With the fixed Render link (for judges)

The user view is hosted at **<https://xcelerate-sqyz.onrender.com>**. The laptop still runs
the cameras and sends counts up with a secret key (`QS_CAMERA_KEY` from Render's
**Environment** tab):

```powershell
python app.py --serve --no-window --camera 0 --camera-backend dshow --cloud https://xcelerate-sqyz.onrender.com --cloud-key (Read-Host "Render camera key")
```

This Windows command selects camera `0` with DirectShow, the working combination for
the tested Logitech C920 setup. Stop an existing run with **Ctrl+C** before restarting.
Watch **Demo 1** at <http://localhost:8000/detect.html>; Render receives counts only.
On macOS or Linux, use `--camera-backend auto` instead of `dshow`.

`--cloud` defaults to Demo 1 (`--area test`) and also starts the Demo 2 clip
(`--no-demo2` to skip it). The admin page's QR code becomes the Render link. Demo 1 and
Demo 2 show **Demo feed reporting** while the laptop is running; about a minute after it
stops they show **Demo feed offline**, and the rest of the map keeps working. Reporting
describes recent processing, including the prerecorded Demo 2 clip.

Render's free plan sleeps after ~15 minutes without visitors; the first visit then takes
30-60 s. The laptop's counts keep it awake, so start the command a few minutes before you present.

### C. Backup: no working webcam

Count people in the clip instead of the webcam:

```powershell
python app.py --serve --area test2 --no-window --public --video demo_videos\library.mp4
```

Stop any of these with **Ctrl+C**. Leave out `--no-window` to also get the OpenCV window.

For an external USB camera, start with index `0`. If that selects a different device,
try `1` or `2`; indexes depend on the computer and capture backend. For example, on Windows:

```powershell
python app.py --camera 0 --camera-backend dshow --device auto --confidence 0.5 --imgsz 640 --width 1280 --height 720 --fps 30
```

Windows defaults to `dshow`; other platforms default to `auto`. Use
`--camera-backend auto` to let OpenCV choose the backend. Camera resolution
and FPS are requests; a camera may use its nearest supported mode. Detection options
also apply to recorded clips and Demo 2; Demo 2 keeps its tuned confidence thresholds.
For a primary `--video` with a zone sidecar, the default confidence of 0.5 is replaced
by the existing zone threshold of 0.3. An explicit 0.5 is currently treated the same as
the default; other explicit values are retained. This existing tuning is not model validation.
Higher `--imgsz` values can help with small people but need more processing time and
memory. See [Ultralytics prediction settings](https://docs.ultralytics.com/modes/predict/).

## Options

| Option | What it does |
| --- | --- |
| `--serve` | Starts the backend in the same process. |
| `--area ID` | Study area the camera counts for (`test` = Demo 1, `test2` = Demo 2). `--list-areas` prints them all. |
| `--no-window` | No OpenCV window; watch the boxed video on the admin page. |
| `--public` | Public `trycloudflare.com` link + QR code for phones. Admin and video stay private. |
| `--cloud URL` / `--cloud-key KEY` | Also send counts to the hosted user view (Render). |
| `--demo2 CLIP` / `--no-demo2` | Run a looping clip as a second camera (Demo 2), or don't. |
| `--video CLIP` / `--speed N` | Use a clip instead of the webcam; `--speed 0.25` plays it at quarter speed. |
| `--camera N` | Built-in or external USB camera index (`0` by default; try `1` or `2` if needed). |
| `--camera-backend NAME` | `dshow` (Windows default), `auto` (default elsewhere), `msmf` (Windows), or `v4l2` (Linux). |
| `--width W` / `--height H` / `--fps N` | Requested capture settings (default 1280 x 720 at 30 FPS). |
| `--device DEVICE` | `auto` (default), `cpu`, `cuda`, or a GPU index (`0` / `cuda:0`). Unavailable or failing CUDA falls back to CPU. |
| `--model PATH` | `yolo11n.pt` (default), `yolo11s.pt`, `yolo26n.pt`, `yolo26s.pt`, or custom weights. |
| `--imgsz N` | Inference image size (default 640). |
| `--iou N` | NMS overlap threshold, 0-1 (default 0.45). |
| `--confidence C` | Minimum detection confidence, 0-1 (default 0.5). |
| `--api URL` | Publish to a backend elsewhere instead of this laptop. |

Run `python app.py --help` for the full list. Defaults are in `config/settings.py`.

## How counting works

- **Configurable YOLO** finds people in each frame (`detection/detector.py`); YOLO11n
  remains the baseline. Overlapping and
  nested duplicate boxes are removed (`detection/dedupe.py`).
- **Counting zones.** A clip can have a `<name>.zones.json` next to it that marks the study
  areas. Only those are counted, so glass, reflections and other floors are ignored, and
  each zone is cut from the full-resolution frame so far-away people look bigger to YOLO
  (`detection/zones.py`). No reproducible annotated accuracy evaluation is included yet.
  Clips without zones are scanned in overlapping tiles instead (`detection/tiled.py`).
- **Steady numbers.** The published count is a rolling median of the last 31 frames, sent
  every 3 s (`config/settings.py`).
- **% busy** compares a study area with the busiest it has been in the last two weeks, so
  100% means as busy as it gets. A building's number is the average of its areas.

## What's where

| Path | What it is |
| --- | --- |
| `app.py` | Runs the camera(s), YOLO, the counts and (with `--serve`) the backend. |
| `backend/` | FastAPI + SQLite API. `campus.py` lists the buildings and floors; see [BACKEND.md](BACKEND.md). |
| `frontend-samples/student.html` | User view: the campus map and building sheets. |
| `frontend-samples/detect.html` + `detect-live.js` + `admin-theme.css` | Admin page: live video, camera switch, area picker, QR code. |
| `camera/`, `detection/`, `ui/`, `utils/` | Webcam and video input, detection, the OpenCV window, publishing and the phone link. |
| `demo_videos/` | The Demo 2 clip and its counting zones. |
| `render.yaml`, `requirements-web.txt` | Render hosting: the website only, no YOLO. |

## Tests

No webcam or model download needed:

```powershell
python -m pip install httpx
python -m unittest discover -s tests -v
```

Tests use `unittest`; pytest is unnecessary. `httpx` enables FastAPI integration tests.
The optional student-label tests execute production JavaScript with Node.js and report
a skip if Node is unavailable; Node is not needed to run the app. Actual CPU smoke
checks and untested hardware/version limits are recorded in the validation report.

## Troubleshooting

**The camera won't open.** Check the connection, the OS camera permission, and that no
other app (Zoom, Teams, a browser tab) is using it. Try `--camera 1`.
For a Windows USB camera, also try `--camera-backend dshow` or `--camera-backend msmf`.

**YOLO uses CPU despite an NVIDIA GPU.** Run the CUDA check above with the Python
executable used to start QuiteSpot. Confirm the PyTorch build supports CUDA and the
NVIDIA driver is compatible. If inference logs a CUDA error, QuiteSpot retries on CPU;
lower `--imgsz` or stop other GPU workloads if memory was exhausted, then restart to
try the GPU again.

**Windows: WinError 4551 naming `torch/lib/c10.dll`.** An Application Control policy blocked
PyTorch before YOLO could load; downloading `yolo11n.pt` won't fix it. The device
administrator needs to approve the blocked binaries (Event Viewer > Applications and
Services Logs > Microsoft > Windows > CodeIntegrity > Operational, event 3077). See
Microsoft's [App Control troubleshooting guide](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/operations/appcontrol-debugging-and-troubleshooting).
Then check with `python -c "import torch; print(torch.__version__)"`.
