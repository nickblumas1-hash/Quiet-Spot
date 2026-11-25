# Initial V2 implementation report

Completed locally on 2026-11-25. This closes the master brief's **Initial Task**, not all of Phase 1. The next increment requires review of this integration. No commits, pushes, merges, production deployments, schema migrations or destructive database operations were performed.

## Implemented

- Audited README/backend documentation, CLI and application lifecycle, capture sources, all detection modules, configuration, API/storage/simulation, student/admin frontend, preview/publishing/tunnel utilities, tests, dependency files and Render configuration. The checkout started with a clean worktree.
- Created project instructions, phase roadmap, functional and non-functional trackers, and current/proposed architecture. The Phase 3 proposal specifies **Option A: stylized purple 3D campus**, its component hierarchy, page layout/navigation, state/geometry boundaries, interactions, fallback and staged React/TypeScript/Tailwind evaluation. No 3D/frontend migration was started.
- Reused the existing model-selection pipeline for YOLO11n/s and YOLO26n/s/custom weights. YOLO11n remains the default. Added blank-path validation, a lazy YOLO26 package-version check, clearer help and complete model/device/confidence/image-size/IoU startup logs. Existing CPU fallback, zones, tiling, duplicate removal, smoothing, camera/video input and numeric publishing remain in place.
- Raised the local Ultralytics requirement to `>=8.4.0`, the [official YOLO26 release](https://github.com/ultralytics/ultralytics/releases/tag/v8.4.0). Declared `packaging>=20.0` explicitly for version parsing. Installed packages already satisfy these requirements; no package installation or upgrade was performed. Web-only dependencies remain unchanged.
- Corrected student data labels while preserving layout, CSS, navigation, API fields and occupancy values. Server connection says **Connected**; current values distinguish **Simulated**, **Camera readings**, **Mixed camera + simulated**, and demonstration reporting/offline. The page explains that camera readings can be live or prerecorded, history may include simulation, and future typical values are simulated rather than predictions.
- Corrected local-versus-cloud video wording and removed an unsupported legacy numerical accuracy claim from README/application commentary. Ignored all `.pt` checkpoints rather than only the default model.

## Partial and deferred functionality

| Area | Result and remaining acceptance |
| --- | --- |
| Model support | Configuration/propagation tested for four named models and custom paths. Actual CPU inference checked for YOLO11n and YOLO26n only. Larger variants and real CUDA execution remain untested. |
| Phase 1 | Initial model integration complete; comparative benchmarks, human ground truth, anonymous tracking, directional events and real-scene accuracy validation have not begun. No superiority or new default is justified by this evidence. |
| Provenance | Labels now disclose simulation/demo ambiguity. Storage still distinguishes only `camera` and `sim`; recorded clips are stored as camera, and historical aggregates may mix sources. Full observation-time/camera/source/completeness metadata is Phase 2 work. |
| Backend/platform | Existing FastAPI/SQLite and public-access tests pass. Registered cameras, safe cross-camera aggregation, PostgreSQL, migrations, SSE/WebSockets, authenticated roles and production durability remain incomplete/not started. |
| Student experience | Existing SVG map/list/detail layout retained. Phase 3 3D geometry, controls, hover/focus, rendering, 2D context-loss fallback, frontend migration and browser/accessibility validation are planned only. |
| Seats/ML/personalization | Verified capacities, seat estimation/detection, real-only analytics, forecasting, recommendations, amenities/hours, accounts/preferences/alerts have not been implemented. |

No missing credential or external service blocks the authorized initial work. Hardware, geographic assets and labeled data constrain later validation; they are not represented as completed work.

## Files changed

| Action | Files | Purpose |
| --- | --- | --- |
| Created | `AGENTS.md` | Durable scope, privacy, compatibility, phase and testing instructions |
| Created | `DEVELOPMENT_ROADMAP.md` | Audit findings, required Phase 1 files, staged work and review gates |
| Created | `FUNCTIONAL_REQUIREMENTS.md` | 59 requirements with priorities, allowed statuses, acceptance, sources, testing and limits |
| Created | `NON_FUNCTIONAL_REQUIREMENTS.md` | 24 quality/security/privacy/compatibility/performance requirements and evidence |
| Created | `ARCHITECTURE.md` | Current pipeline/data/API/deployment, proposed 3D components/layout/navigation and migration decisions |
| Created | `INITIAL_IMPLEMENTATION_REPORT.md` | This completion/validation report |
| Created | `tests/test_student_provenance.py` | Five tests execute actual JavaScript label helpers and parse the whole inline script with Node |
| Modified | `detection/detector.py`, `config/settings.py`, `app.py` | Model validation/version errors, logging/help, baseline/tuning preservation |
| Modified | `requirements.txt`, `.gitignore` | Local dependency floor/version parsing and generated checkpoint exclusions |
| Modified | `tests/test_detection.py`, `tests/test_camera.py` | Ten additional model/configuration/error/CLI/wrapper/zone regression tests |
| Modified | `frontend-samples/student.html` | Narrow provenance wording/helper changes; no CSS/layout/API redesign |
| Modified | `README.md`, `BACKEND.md` | Honest behavior, usage, scope, dependency/test setup and architecture links |

No tracked files removed. `yolo26n.pt` was downloaded from the official Ultralytics assets release for local inference validation and is ignored. Existing baseline weights and local data were preserved. Backend handlers/schema, cloud requirements and `render.yaml` were not modified.

## Test environment and actual results

Environment: Windows, Python **3.14.0**, Ultralytics **8.4.218**, PyTorch **2.15.0+cpu**, Torchvision **0.29.2+cpu**, NumPy **2.5.5**, OpenCV **5.1.0.95**, FastAPI **0.165.0**, httpx **0.28.1**, Node **24.16.0**. CUDA was unavailable. Python 3.12 compatibility remains a target, not a result of this run.

| Check | Actual outcome |
| --- | --- |
| Pre-change `python -m unittest discover -s tests -v` | **140 passed**, 0 failed, 0 skipped, 24.769 seconds |
| Focused detector/camera/video suites after implementation | **67 passed** (30 detector, 30 camera/preview, 7 video) |
| Student provenance suite | **5 passed**; production script syntax and helpers exercised; Node available |
| Final `python -m unittest discover -s tests -q` after label refinements | **155 passed**, 0 failed, 0 skipped, **24.912 seconds** |
| `python app.py --help` | Passed; supported names/default/options documented; no model download/camera opening |
| PyTorch/Torchvision imports and `torchvision.ops.nms` | Passed on CPU; test boxes suppressed to index `[0]` |
| Real YOLO11n inference | Passed on first local prerecorded library frame, CPU, image size 320 |
| Real YOLO26n inference | Passed on that local frame through full-frame, configured-zone and tiled adapters, CPU, image size 320; tile input resized to 640 x 360 |
| Real application orchestration smoke | Passed one `app.run_preview` frame using real clip decode, YOLO26n, zones, suppression, counting and smoothing. GUI and network publisher mocked to stop after one frame with no uploads; publisher update/stop and window cleanup asserted. Effective existing zone confidence logged as 0.3. |
| `git diff --check` | Passed |

The first exploratory pytest command could not collect tests because pytest is absent; the repository uses `unittest`, which ran successfully without installing pytest. The first YOLO26 smoke attempt failed to download weights because sandbox networking was blocked; an approved download of the official weights resolved that prerequisite, and subsequent local inference checks passed. Optional Node tests skip explicitly when Node is missing. Backend tests need httpx; the tests' temporary databases do not represent production validation.

Existing FastAPI startup/TestClient deprecation warnings and HTTPError/socket resource warnings were observed before and after these changes. They remain technical debt; passing tests do not mean warning-free operation.

Smoke checks verify that bounded inference paths execute. They provide **no annotated accuracy, MAE/RMSE, precision/recall, comparative FPS/latency, memory or GPU utilization measurement**. No ground truth or benchmark values were invented. No physical webcam, actual display window, browser DOM/layout, mobile screen, screen reader, Python 3.12 environment, real GPU, public tunnel, Render deployment or production API was exercised.

## Material risks and remaining limitations

- **Source integrity:** ordinary offline areas still fall back to simulation, now visibly labeled. The server's `updated` time is response construction time, not per-area observation freshness. A building's current source label does not establish the provenance of its historical busyness baseline.
- **Capacity and analytics:** configured capacities are not audited seat inventories; ordinary counts are clipped at capacity. Historical scales/averages can mix real camera processing and generated data. Do not use them as validated seat availability or training truth.
- **Authentication:** public/Render key and proxy restrictions are covered by local tests, but direct LAN exposure lacks general admin authentication. Keep the local default loopback binding. No campus-camera authorization has been established by this code audit.
- **Persistence/scaling:** Render has no declared persistent disk. SQLite seeding uses a process-local lock; retention, multi-process concurrency, backups, registered-camera aggregation, replay/idempotency and meaningful readiness remain future work.
- **Dependency/hardware coverage:** current installed CPU stack works; exact lower-bound installs, Python 3.12, larger model weights and CUDA still need separate validation. Existing ranges are not a complete reproducible lock.
- **Threshold tuning:** primary zoned videos preserve the legacy behavior that confidence 0.5 (even explicitly supplied) selects the tuned 0.3 zone threshold. Other explicit thresholds remain intact; Demo 2 retains its own tuned thresholds. This is not evidence of optimal thresholds for another model.
- **Geography/visualization:** current relative map positions and proposed masses are illustrative. No surveyed footprints, heights, verified seating, amenities/hours or detailed building assets were supplied. Phase 3 must start with simplified geometry and keep its independent list/2D fallback usable.

## Usage and reproducible checks

From the repository root in PowerShell, update an existing environment if necessary:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Use the current Windows capture/publishing command with `--model yolo26n.pt --device auto` appended to opt in. For a local prerecorded demonstration without cloud publication:

```powershell
.\.venv\Scripts\python.exe app.py --serve --no-window --video demo_videos/library.mp4 --area test2 --model yolo26n.pt --device cpu
```

Open `http://localhost:8000` for the student view or `http://localhost:8000/detect.html` for local administration. Stop with Ctrl+C. Supported official weights download on first use if missing; trusted local weight paths work offline. Use `--model yolo11n.pt` to select the baseline. Existing APIs and the README cloud command remain compatible; set `QS_CAMERA_KEY` in the environment instead of saving secrets in source.

To repeat the bounded model/zone/tile CPU smoke (no network publisher or GUI):

```powershell
@'
import cv2
from detection.detector import PersonDetector
from detection.tiled import TiledDetector
from detection.zones import ZoneDetector, load_zones

clip = 'demo_videos/library.mp4'
capture = cv2.VideoCapture(clip)
ok, frame = capture.read()
capture.release()
assert ok, 'Cannot decode the bundled prerecorded clip'
for name in ('yolo11n.pt', 'yolo26n.pt'):
    detector = PersonDetector(model_path=name, device='cpu', image_size=320)
    detector.detect(frame)
    ZoneDetector(detector, load_zones(clip)).detect(frame)
    TiledDetector(detector).detect(cv2.resize(frame, (640, 360)))
    print(name, 'CPU path smoke passed; no accuracy or benchmark claim')
'@ | .\.venv\Scripts\python.exe -
```

The repeated command checks both families' wrappers; the recorded audit evidence above specifically ran baseline raw inference and YOLO26n raw/zone/tile paths. Do not reinterpret the example as an additional recorded test result.

The existing Render configuration is preserved. No deployment is needed to review this local increment. Review these changes before beginning the remaining Phase 1 benchmarking/tracking work or any later phase.
