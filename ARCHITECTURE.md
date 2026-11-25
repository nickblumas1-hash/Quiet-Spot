# QuiteSpot architecture

Audit date: November 25, 2026. This document distinguishes the existing application from the proposed V2 architecture. The current increment is the repository audit and configurable YOLO26 integration only. Phase 3 below is a design proposal; no 3D scene or frontend migration is implemented by this increment.

## Existing system

```mermaid
flowchart LR
    Webcam[Local webcam] --> Source[CameraHandler / VideoFileSource]
    Video[Local prerecorded clip] --> Source
    Source --> Detector[PersonDetector: configurable YOLO]
    Detector --> Wrappers[Zones or tiles / duplicate removal]
    Wrappers --> Counts[Head count / rolling median]
    Counts --> Publisher[Background CountPublisher]
    Publisher -->|Count, confidence, detection timestamp| API[FastAPI readings API]
    API --> DB[(SQLite readings)]
    Sim[Deterministic simulated data] --> DB
    DB --> PublicAPI[Campus / area / hourly read APIs]
    PublicAPI --> Student[Student HTML dashboard]
    Wrappers --> Buffer[Local frame and statistics buffers]
    Buffer --> Admin[Local admin: MJPEG / camera statistics]
```

The laptop runs camera capture, YOLO and optional OpenCV preview. `--serve` also starts FastAPI in the same process on loopback. `--cloud` additionally publishes numeric readings to a separate cloud backend; it does not forward frames. A second prerecorded demonstration feed has its own model, counter, smoother and publisher. This is a two-feed demo arrangement, not a registered multi-camera platform.

| Responsibility | Existing source | Reuse boundary |
| --- | --- | --- |
| CLI, resource lifecycle, main and second feed orchestration | [app.py](app.py) | Preserve command-line flags and webcam/video behavior. |
| Configurable capture and deterministic cleanup | [camera/cameraHandler.py](camera/cameraHandler.py) | `start/read_frame/release`, context manager; platform-specific backend selection. |
| Paced, looping prerecorded input | [camera/video_source.py](camera/video_source.py) | Same source interface; skips frames when processing falls behind. |
| Model adapter and CPU/CUDA selection/fallback | [detection/detector.py](detection/detector.py), [config/settings.py](config/settings.py) | `detect(frame) -> list[PersonDetection]`, independent of YOLO tensors downstream. |
| Cropped counting zones, tile coordinate remapping and merging | [detection/zones.py](detection/zones.py), [detection/tiled.py](detection/tiled.py) | Wrappers retain the detector interface; global frame coordinates are available for later tracking. |
| Duplicate suppression, head count and stabilization | [detection/dedupe.py](detection/dedupe.py), [detection/counter.py](detection/counter.py), [detection/smoother.py](detection/smoother.py) | Reuse independently of model family. Smoothing is not tracking. |
| Local count-based crowd classification | [detection/classifier.py](detection/classifier.py) | Separate from the public historical busyness scale. |
| Local visualization | [ui/dashboard.py](ui/dashboard.py), [utils/visualization.py](utils/visualization.py) | Optional preview, annotations, rolling processing throughput. |
| Nonblocking numeric publishing and local API startup | [utils/publisher.py](utils/publisher.py) | Latest-value background publisher, optional cloud/local fan-out; no durable offline queue. |
| Local JPEG/statistics sharing | [utils/frame_buffer.py](utils/frame_buffer.py) | Two thread-safe in-memory feed buffers, original and annotated frames. |
| Optional public link | [utils/tunnel.py](utils/tunnel.py) | Cloudflare quick-tunnel subprocess, public URL and QR integration. |
| API, aggregation, public-access middleware and static pages | [backend/main.py](backend/main.py) | Keep all existing routes and response fields compatible. |
| SQLite transactions | [backend/db.py](backend/db.py) | Context-managed connections, rollback, WAL and ten-second busy timeout. |
| Campus configuration and generated observations | [backend/campus.py](backend/campus.py), [backend/simulate.py](backend/simulate.py) | Existing building/area IDs are the source of truth; generated data remains demonstration data. |
| Student map and building details | [frontend-samples/student.html](frontend-samples/student.html) | Existing layout, selection workflow, purple tokens, SVG paths and relative map positions. |
| Local administrative page | [frontend-samples/detect.html](frontend-samples/detect.html), [frontend-samples/detect-live.js](frontend-samples/detect-live.js), [frontend-samples/admin-theme.css](frontend-samples/admin-theme.css) | Preserve local camera controls and backend-injected hooks. |

YOLO11n remains the default/baseline. Selection of another supported model must stay within `PersonDetector`; neither occupancy APIs nor scene components should depend on YOLO output types. Existing CLI options already include model path, confidence, IoU, inference size and device, so the initial integration extends these interfaces rather than creating a second inference pipeline.

## Existing persistence and occupancy semantics

SQLite has one `readings` table: `id`, `area_id`, Unix-second `ts`, `count`, optional `avg_conf`, and `source`. Indexes cover `(area_id, ts)` and `(area_id, source, ts)`. Buildings and areas live in Python configuration; there are no persistent building, floor, camera, event, forecast or user tables. `QS_DB` selects the database path; the default is `data/quietspot.db`.

Database writes use transactions. WAL allows readers during writes; simulated history is computed outside write transactions and committed in batches of 500. The seeder lock is process-local, so these measures do not establish safe multi-process seeding or arbitrary multi-camera scale. There is no schema migration, retention, backup or idempotency framework.

An area's recent `camera` reading takes precedence for 60 seconds. Ordinary areas then fall back to deterministic simulation; test areas are excluded from seeding and instead show camera offline. On first use, the backend generates 21 days of simulated observations, with five-minute spacing for the recent day and 15-minute spacing for older history.

Public `busyness` is a score from 0 to 100 relative to the area's historical 95th-percentile count over 14 days; it is not a percentage of verified seats. Thresholds are Quiet below 40, Moderate from 40 through 74, and Busy from 75. Building values are the unweighted mean of known area scores in the student frontend. The response's separate `percent` uses configured capacity. Ordinary-area counts are currently clipped to that configured capacity, which must be reconsidered before collecting unbiased measurements or estimating seating.

`typical_by_hour` currently uses simulated history only. Past-hour chart averages can combine generated and camera observations; future hours are simulated typical values, not model forecasts. Missing chart buckets can be forward-filled. Historical claims therefore need source and completeness information before they can represent measured campus behavior.

## Existing API and page contracts

| Method and route | Contract and behavior |
| --- | --- |
| `GET /api/health` | Returns `{"ok": true}`; does not verify database readiness or seed completion. |
| `GET /api/campus` | `{updated, buildings:[{id,name,areas:[...]}]}`. Each area has `id`, `name`, `floor`, `kind`, `capacity`, `count`, `percent`, `busyness`, `level:{key,label}`, `vs_usual`, `live`, `confidence`, `history`, and `quietest_later`. `updated` is an America/Toronto ISO timestamp for response construction, not an observation timestamp. |
| `GET /api/areas` | Flat list of `{id,name,building,capacity,kind}` for camera pickers. |
| `GET /api/areas/{area_id}` | Area state plus `building` and `typical_by_hour[24]`; unknown ID returns 404. |
| `GET /api/buildings/{building_id}/today` | `{id,name,hours:[{hour,label,when,busyness,level}],hint}` for 7 AM through 11 PM; `when` is `past`, `now` or `future`; unknown building returns 404. |
| `POST /api/areas/{area_id}/readings` | JSON `count` from 0 to 2000, optional confidence from 0 to 1 and optional positive integer Unix-second `timestamp`. Returns 201 and `{ok,area_id,count}`. Rejects timestamps more than ten seconds ahead and clamps tolerated future timestamps to server time. Writes `source='camera'`, including for prerecorded input. |
| `GET /api/camera?feed=1` | Local administrative statistics and active feed names; inactive buffers report `active:false`. Feed `2` is the second demo. |
| `PUT /api/camera?feed=1` | `{area_id:string|null}` reassigns or pauses a running feed; validates area ID, active publisher, loopback host and same-origin browser request when an Origin is present. |
| `GET /api/stream?feed=1&view=processed` | Local-only MJPEG; `view=original` selects unannotated frames; inactive feed returns 503. |
| `GET /api/share` | Local-only `{url,qr_svg}` for the configured public student link. |
| `/`, `/student.html` | Existing student map. `/index.html` redirects permanently to `/`. |
| `/detect.html` | Existing local admin page; server injects `detect-live.js` and `admin-theme.css`. |

API routes precede the static frontend mount. `QS_FRONTEND` can change the frontend directory. The current student page waits for each campus request to finish before scheduling another after three seconds; a selected building's hourly chart refreshes once a minute. The admin statistics poll runs every second. There is no SSE or WebSocket occupancy channel.

## Security, privacy and deployment boundary

The local camera backend should stay bound to loopback. Public-request middleware treats `RENDER=true` or recognized forwarding/Cloudflare headers as public access: it blocks admin pages, streams, camera controls, API documentation and all non-read methods except a keyed occupancy POST. `QS_CAMERA_KEY`, when configured, is compared with the request's `X-QS-Key` for readings. On Render, an absent key leaves public writes blocked. The shared key is not user authentication or a per-camera credential.

This boundary is covered by existing public/cloud API tests, but it depends on correct binding and trusted hosting/proxy configuration. A server exposed directly on another network without recognized forwarding headers does not acquire full administrative authentication. CORS allows all origins; there is no role model, rate limiting, credential rotation workflow or event audit trail.

Frame processing and the optional JPEG stream stay on the local camera machine. Numeric publishing sends count, detection timestamp and optional confidence only. The cloud backend receives no video through this publisher. The local backend does read in-memory JPEGs for `/api/stream`; privacy documentation must distinguish that local administrative stream from cloud transmission. No facial identification, appearance embeddings or persistent personal identity are implemented.

[render.yaml](render.yaml) installs [requirements-web.txt](requirements-web.txt) and starts `uvicorn backend.main:app` with the platform port. It sets Python 3.12.7 and generates a camera key. YOLO/OpenCV/PyTorch stay in the laptop's [requirements.txt](requirements.txt). No persistent disk is declared, so durable hosted SQLite history across replacement/redeployment is not established. No production configuration was changed or deployed during this audit.

## Current UI audit and reusable structure

The student interface already uses deep Western-inspired purple `#4F2683`, light neutral panels, status colors and rounded labels. At desktop widths of at least 900 pixels it presents the SVG campus map on the left and a scrollable building/detail panel on the right. On mobile the panel becomes a draggable bottom sheet. Existing roads, Thames River SVG path and the `PLACES` table provide relative campus layout, not surveyed geography.

Map pins and list buttons call the same `openDetail` function and share one `selected` ID. Detail closing restores focus, Escape closes the detail, buttons have accessible names, and reduced-motion CSS exists. These are useful foundations; server HTML tests do not verify actual browser focus, touch interactions, contrast or mobile usability. The live camera summary and demo rows are separate from physical campus buildings; a future scene must not invent a physical location for a demo camera.

The pre-change audit found material provenance gaps: a successful refresh was labeled “Live” even when values were simulated, generated observations were described as “typical,” and mixed building scores could be labeled wholly camera-counted. The initial increment makes a narrow wording/provenance correction without changing layout, styles or APIs: simulations, mixed aggregates, demonstration feeds and simulated typical hours are explicitly identified, and camera readings are described as potentially live or prerecorded. The underlying schema still cannot distinguish actual camera observations from recorded clips. Phase 2 must supply the full source/freshness contract before these displays can claim measured live campus status.

## Proposed Phase 3 architecture: Option A, stylized 3D campus

This is the required future art direction: a clean, modern, lightweight product visualization made from simplified extrusions or softened blocks. Use simple roofs only where helpful, readable paths/roads, an illustrative Thames River and restrained landscaping. Approximate positions, dimensions and heights must be labeled illustrative unless sourced and attributed. Do not build a photorealistic digital twin or wait for detailed architectural assets.

Purple remains dominant: purple-tinted neutral buildings, light lavender/off-white ground, deep purple type and controls, brighter purple selected geometry and subtle purple hover emphasis. Occupancy green/orange/red and unavailable gray are small dots, badges, outlines or modest highlights, with text equivalents. They do not replace the base material of every building. Use rounded white/light label pills, purple accents and subtle shadows. Avoid generic blue styling, dark monochrome, neon, excessive gradients and glow.

### Component hierarchy, page layout and navigation proposal

```text
StudentDashboard
  DashboardHeader
    Brand / ConnectionStatus / LastUpdated / ExistingViewNavigation
  CampusWorkspace
    CampusViewport                         [dominant left region]
      CampusSceneBoundary                  [lazy load, errors, context loss]
        CampusScene
          CampusGround / CampusRoads / CampusRiver / Landscaping
          CampusBuilding[]
            BuildingMesh / BuildingLabel / OccupancyMarker / BuildingHighlight
          CameraController
      MapControls                          [rotate, pan, zoom, reset, 2D option]
      OccupancyLegend / MapLoadingAndError
      Campus2DFallback
    BuildingSidebar                        [scrollable right region]
      LiveCameraSummary
      SearchBar / FilterPanel               [incremental later enhancement]
      BuildingList / BuildingCard[]
      BuildingDetailsPanel
        OccupancySummary / DataSourceIndicator
        FloorAreaList / OccupancyChart
        FloorSelector                      [only when reliable data exists]
```

Keep `/` as the student dashboard and preserve existing aliases/redirects. Building selection opens the right-side detail flow, with a back/close action returning to the list; it does not require a new route. Preserve local Student/Admin navigation and hide administrative links for public visitors. On mobile retain a usable map plus collapsible list/bottom sheet, with readable controls and touch gestures. Do not introduce profile, forecast, seating or comparison controls before their backing functionality exists.

### Technology evaluation and incremental migration

| Candidate | Evaluation and decision |
| --- | --- |
| React + TypeScript | Suitable for shared interaction state, explicit API types and R3F components. Adopt in Phase 3 in bounded pieces; the current Python/HTML application does not need React for the model integration. |
| Vite | Proposed frontend bundler; evaluate a reproducible static build and Render artifact strategy before switching served assets. Node is not introduced in this increment. |
| Three.js + React Three Fiber + Drei | Preferred future scene stack. Start with primitives/extrusions, accessible HTML label overlays and bounded camera controls. Keep model/state logic outside meshes. |
| Tailwind CSS | Optional styling tool for the later React components. Preserve existing tokens; scope preflight/style effects so local admin CSS remains stable. It is not a prerequisite for a functioning campus scene. |
| React Router, TanStack Query, Recharts, icon libraries | Defer unless a concrete requirement justifies them. Existing routes, controlled polling and small chart can be preserved first. |

Recommended sequence: introduce a typed occupancy adapter and selection bridge while retaining the existing shell; mount a lazy 3D island only inside the current map region behind a reversible feature flag; synchronize selection through one owner shared with the existing sidebar; then migrate list/detail components one at a time. Remove duplicate legacy state only after parity checks. Do not let the optional framework migration block simplified campus geometry.

Keep FastAPI API paths and response compatibility. A future `frontend/` may build static assets served by the existing backend; validate Node/build availability or a separately built artifact with the Python Render deployment before changing its build command. Keep admin hooks available and APIs mounted ahead of static routes. No new public hosting platform, backend rewrite or deployment is needed for this design.

### State, geometry and camera responsibilities

Use one state owner for `selectedBuildingId`, `hoveredBuildingId`, occupancy-by-building, filters and view mode. Map clicks, label clicks and sidebar selection all dispatch the same selection action. A separate camera controller receives focus/reset commands; data refreshes update values without resetting the camera or selection. Cancel obsolete focus transitions when selection changes and respect reduced-motion preferences.

Define a geometry registry keyed by existing backend building IDs. Its illustrative position, rotation, footprint, height and optional asset reference are presentation metadata, not occupancy records. `BuildingMesh` can later render a GLB in place of an extrusion through this adapter without changing selection or API logic. Unknown geometry should preserve a usable list entry and diagnostic state rather than drop the building. Do not infer verified architectural floor counts from the number of monitored areas.

Start with an elevated/isometric camera, bounded rotate/pan/zoom, explicit reset and smooth focus on selection. Prevent movement below ground or excessive departure from campus. Distinguish clicks from drags and support mouse and touch. Labels should project to readable light pills, prioritize hovered/selected labels and manage overlap as zoom changes. Hover state must have keyboard/list equivalents.

### Proposed provenance contract, not an existing API guarantee

Phase 2 should add source and freshness metadata while retaining legacy fields. Proposed source values are `LIVE_CAMERA`, `RECORDED_VIDEO`, `SIMULATED`, `HISTORICAL_ESTIMATE`, `ML_FORECAST`, `EXTERNAL`, and `UNAVAILABLE`. Include observation timestamp, update timestamp, camera ID where applicable, confidence when available, freshness and completeness. Distinguish mixed building aggregates explicitly rather than taking a single live area as evidence that an entire building is live.

Unknown counts, capacities, seat estimates or forecasts must be null/unavailable, distinct from measured zero. Keep historical busyness separate from verified physical capacity. Map labels, sidebar, details, chart and any future forecast mode must carry consistent source labels. Existing `live:false` alone cannot distinguish simulation from a real historical estimate. Recorded clips must never be labeled real-world live occupancy; camera outages must not silently replace observations with generated data.

### Accessibility, performance and acceptance boundaries

Retain an explicit 2D option and complete keyboard-accessible building list for unsupported WebGL, context loss, lower-performance devices and users who prefer it. Scene failure must not stop polling or list/detail interaction. Use readable text plus color, visible focus, status announcements and reduced-motion camera transitions. Test keyboard-only selection, focus return, screen reader labels, touch behavior and responsive layout in a browser.

Reuse geometry/materials, instance repeated trees where helpful, cap device pixel ratio in low-quality mode, avoid expensive postprocessing, bound shadows and dispose resources. Update occupancy materials/labels without rebuilding the campus. Render on demand when interaction/data changes allow it. Measure actual frame time, memory, loading behavior and label readability on an ordinary CPU-only laptop and representative mobile hardware before claiming performance targets.

Scene tests should cover selection synchronization, live updates with stable camera position, hover/selected states, focus/reset and reduced motion, unknown geometry, filtering, API errors, mixed/stale/simulated provenance, WebGL unavailable/context loss and mobile/list fallback. These tests and all 3D performance measurements remain future work.

## Validation evidence and limits

The pre-change baseline ran `python -m unittest discover -s tests -v`: **140 tests passed in 24.769 seconds**. The final regression run passed **155 tests in 24.912 seconds**, with no failures or skips. Deprecation/resource warnings were observed; a passing test result does not mean warning-free operation. Final integration validation is recorded in [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) and the [completion report](INITIAL_IMPLEMENTATION_REPORT.md).

The inspected environment is Windows with Python 3.14.0, Ultralytics 8.4.218, PyTorch 2.15.0+cpu and Torchvision 0.29.2+cpu. Package imports and a Torchvision NMS operation passed. Real-weight CPU smoke checks completed on the first frame of the local library clip at inference size 320: YOLO26n with raw, zone and tiled inference, and raw YOLO11n as baseline. These establish bounded loading/inference-path evidence, not measured accuracy or a comparative performance benchmark. Larger model variants, a full video run, Python 3.12, actual GPU inference, camera hardware, browser interactions, Render deployment and 3D rendering remain unvalidated here. CUDA is unavailable.
