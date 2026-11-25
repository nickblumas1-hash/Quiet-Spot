# QuiteSpot V2 development roadmap

Audit date: November 25, 2026. The immediate scope is the master's **Initial Task**: audit the repository, document requirements and architecture, integrate configurable YOLO26 support while retaining YOLO11n, add relevant regression tests, and report actual evidence. The full Phase 1 through Phase 6 roadmap below is planned work. It is not a claim that those phases are implemented or authorized to begin immediately.

The required Phase 3 art direction is **Option A: stylized 3D campus**, with Western-inspired purple identity. Preserve the current map-left/buildings-right workflow. No student interface redesign belongs in this initial increment or Phase 2 beyond minor functionality/provenance support.

## Evidence and initial audit

The existing test suite was run before significant changes:

```powershell
python -m unittest discover -s tests -v
```

Baseline result: **140 tests passed in 24.769 seconds**. Deprecation/resource warnings were observed. Tests use mocked detectors/cameras and temporary backend databases; passing them does not establish physical webcam, GPU, browser, deployment, measured accuracy or 3D performance validation.

Inspected Windows environment: Python 3.14.0, Ultralytics 8.4.218, PyTorch 2.15.0+cpu and Torchvision 0.29.2+cpu. Imports and a Torchvision NMS operation passed. Real-weight CPU smoke checks completed on the first local library-clip frame at inference size 320: raw/zone/tiled YOLO26n and raw YOLO11n. This is bounded integration evidence, not an accuracy or performance benchmark. CUDA is unavailable. Larger variants, a full clip, physical webcam, GPU and Python 3.12 remain untested. Final post-change suite: **155 tests passed, 0 failed, 0 skipped in 24.912 seconds**. The [completion report](INITIAL_IMPLEMENTATION_REPORT.md) records focused tests, application smoke scope, warnings and usage. No benchmark results or annotated ground truth are inferred from imports, smoke checks or unit tests.

| Area | Audit finding | Source / existing tests |
| --- | --- | --- |
| Local inputs | Configurable webcam backend/resolution/FPS and paced looping video already exist, with cleanup and error paths. Physical camera behavior remains hardware-dependent. | [camera/](camera/), `test_camera.py`, `test_video_source.py` |
| Detection | Model path, confidence, image size, IoU and device options already exist; YOLO11n is the baseline. Upgrade the existing adapter for YOLO26, avoiding a parallel pipeline. | [app.py](app.py), [detection/detector.py](detection/detector.py), `test_detection.py`, `test_cloud.py` |
| Occupancy counting | Direct frame head counts, rectangular zones, tile merging, nested duplicate removal and rolling median smoothing exist. Tracking, directional events and seat detection do not. | [detection/](detection/), counting/dedupe/smoother/zone tests |
| Publication and demo feeds | Background numeric publication, local/cloud fan-out, two local feed buffers, clip demo and area reassignment/pause exist. Independent camera registration and safe cross-camera aggregation do not. | [utils/publisher.py](utils/publisher.py), [utils/frame_buffer.py](utils/frame_buffer.py), publisher/cloud/stream tests |
| Backend | FastAPI, validated reading posts, timestamp/confidence persistence and SQLite WAL/transaction concurrency exist. No ORM, migrations, PostgreSQL, SSE or WebSockets. | [backend/main.py](backend/main.py), [backend/db.py](backend/db.py), API/concurrency tests |
| Student interface | Purple SVG campus map, building scores, live-camera summary, scrollable list, selection/details, monitored floor/area rows and hourly chart exist. No 3D, search/filtering or frontend toolchain. | [frontend-samples/student.html](frontend-samples/student.html), HTML-response tests only |
| Data provenance | DB distinguishes `camera`/`sim`; public responses expose `live`. Prerecorded input is posted as camera. Initial UI wording now identifies simulated/mixed/demo data; the full source contract and measured historical analytics remain partial/missing. | [backend/main.py](backend/main.py), [backend/simulate.py](backend/simulate.py), [frontend-samples/student.html](frontend-samples/student.html) |
| Privacy/auth | Cloud publisher transmits numeric readings only. Public middleware blocks admin/video; cloud writes use a shared key. Local MJPEG exists. General admin auth, per-camera keys and role authorization are missing. | [utils/publisher.py](utils/publisher.py), public/cloud/stream tests |
| Deployment | Separate web dependencies and Render blueprint exist. No persistent disk is declared; hosted history durability, Python 3.12 runtime and production configuration were not exercised. | [requirements-web.txt](requirements-web.txt), [render.yaml](render.yaml) |
| Advanced V2 features | Comparative benchmarks, anonymous tracking, entry/exit counts, reliable seating estimates, genuine forecasting, recommendations and personalization are not implemented. | Future phases below |

Strengths to retain: small composable detector wrappers, a model-independent `PersonDetection` type, camera/video source symmetry, nonblocking publication, temporary-database API tests, WAL and bounded seeding transactions, local/private video boundary, and the existing purple student UI and shared selection flow. [ARCHITECTURE.md](ARCHITECTURE.md) records exact APIs, current limitations and the proposed component hierarchy.

### Technical debt and risks identified before implementation

- **P0 data honesty:** The audited header's “Live” meant a successful refresh; the initial increment corrects wording and explicitly labels simulated/mixed/demo values without a visual redesign. Ordinary disconnected areas still revert to synthetic data, future chart values still use simulated typical history, and the schema cannot identify prerecorded input. Add full source/freshness contracts before these values drive measured campus claims.
- **P0 occupancy semantics:** Historical busyness is not verified capacity. Ordinary-area counts are clipped to configured capacity; do not interpret this as seat availability or a reliable measurement above capacity.
- **P1 deployment durability:** Render SQLite is not backed by a declared persistent disk. Verify storage/backup requirements before claiming production historical retention.
- **P1 trust boundary:** Keep local admin on loopback. Forwarding-header/public-host detection is not general user authentication; directly exposing the server elsewhere can expose admin/video. Shared keys lack camera identity, replay protection and rotation/audit workflow.
- **P1 growth and reliability:** Seeding locks are process-local; history reads can scan/sort many rows; no retention or aggregate tables exist. Startup seeding errors are not reflected in the constant health response. Dependency ranges do not provide a reproducible lock, and deprecation/resource warnings remain to investigate.
- **P1 validation:** No labeled count dataset, comparative model measurements, recorded target hardware benchmark, browser interaction suite, representative mobile measurements or institutional authorization evidence is provided. Historical numeric accuracy claims in comments are not substitutes for reproducible evaluation.
- **P2 maintainability:** Campus IDs/positions are split between backend configuration and frontend `PLACES`; the proposed geometry registry should reference existing IDs. Keep changes incremental rather than reorganizing the repository to match a speculative target tree.

## Initial increment: configurable YOLO26 integration

Status: audit completed; configurable integration and real-weight CPU smoke checks implemented; final regression-suite results recorded in the completion report. Minor student wording changes explicitly label demonstration data without changing its layout, styles or API behavior. This increment does not complete all Phase 1 acceptance criteria.

1. Preserve existing user changes and run the baseline suite.
2. Audit existing flags and reuse `--model`, `--device`, `--confidence`, `--imgsz` and `--iou`.
3. Establish compatible Ultralytics/PyTorch/Torchvision behavior for YOLO11n, YOLO11s, YOLO26n and YOLO26s. Retain `yolo11n.pt` as the default until a measured comparison justifies a change.
4. Keep model loading and family-specific inference behavior in the existing detector adapter. Preserve person filtering, global coordinates, zone/tile wrappers, duplicate removal, median smoothing, both feed paths and the existing publisher/API format.
5. Handle invalid configuration, missing/custom weights, initialization failures and unavailable/failing CUDA with actionable messages. Log selected model/device/inference configuration without credentials.
6. Add deterministic tests for changed behavior, with fake weights/model results and no required model download or webcam. Perform optional real-weight CPU smoke checks separately when feasible; distinguish them from benchmarks.
7. Run relevant and full regression tests, update requirements/documentation and report outcomes, unavailable hardware and external limitations.
8. **Stop for review of this initial integration.** Do not begin tracking, PostgreSQL, frontend implementation or predictive ML in this increment.

Files necessary to inspect or change for this increment:

| Files | Purpose |
| --- | --- |
| [config/settings.py](config/settings.py) | Retain baseline defaults and document configurable inference settings. |
| [detection/detector.py](detection/detector.py) | Model selection, inference adapter, validation, initialization errors and CPU/CUDA behavior. |
| [app.py](app.py) | Existing CLI propagation into primary and second feed; startup logging/help as needed. |
| [requirements.txt](requirements.txt), [.gitignore](.gitignore) | Compatible local inference dependency declaration; prevent generated weights/caches from entering source control. Keep cloud dependencies separate. |
| [tests/test_detection.py](tests/test_detection.py), [tests/test_video_source.py](tests/test_video_source.py), [tests/test_cloud.py](tests/test_cloud.py), [tests/test_student_provenance.py](tests/test_student_provenance.py) | Model-family behavior, error handling, option propagation and explicit demonstration labels; retain the existing regression suite. |
| [AGENTS.md](AGENTS.md), [README.md](README.md), [FUNCTIONAL_REQUIREMENTS.md](FUNCTIONAL_REQUIREMENTS.md), [NON_FUNCTIONAL_REQUIREMENTS.md](NON_FUNCTIONAL_REQUIREMENTS.md), this roadmap and architecture | Scope, verified evidence, use instructions, audit findings and future design. |

No frontend or backend API/database rewrite is required to select a YOLO26 model. The narrow student-label correction separately addresses the user's no-fabricated-statistics constraint while preserving the existing interface. Actual changed files and final test counts belong in the completion report rather than being inferred from this candidate list.

Exit evidence: tests cover the supported model names and real adapter behavior at the appropriate level; baseline still works; invalid configuration fails clearly; hardware/download limitations are stated; no performance or accuracy superiority is claimed without measurement. A mock-based pass does not by itself prove real YOLO26 inference or CUDA compatibility.

## Remaining Phase 1: measured vision and anonymous counting

Begin only after the initial model integration is reviewed. Keep student UI work limited to minor functionality support.

| Work package | Deliverables and evidence required |
| --- | --- |
| Reproducible model comparison (P0) | `benchmarks/benchmark_models.py`, counting evaluation, a documented annotation schema, CSV results and plots. Compare YOLO11n/s and YOLO26n/s with the same videos, confidence, resolution and hardware. Measure inference/end-to-end latency, FPS, memory, CPU and available GPU utilization, MAE/RMSE and precision/recall only where valid labels exist. Commit no invented annotations or measurements. |
| Independent anonymous tracking (P0) | Local ByteTrack or compatible tracker after tile/zone detections are remapped/merged into one frame coordinate system. Temporary IDs, per-camera state, occlusion/lost-track handling, source-change reset, enable/disable option and local admin visibility. Never identify people across cameras. |
| Entry/exit occupancy (P0) | Configurable boundaries, direction, debouncing, entry/exit totals, known initial count, reconciliation and nonnegative occupancy. Retain direct head-count mode. |
| Robustness evaluation (P0) | Test empty/crowded rooms, movement/stationary people, distance, reflections, occlusion, poor lighting, camera loss, different angles and multiple entrances. Document annotated evidence and failure conditions. |

Required tests include simultaneous crossings, direction changes, repeated near-boundary motion, tracking loss, reset, reconciliation and negative-count prevention. Compare processing modes and verify CPU operation; exercise CUDA on available supported hardware. Log counts and quality with correct provenance for future historical collection, without claiming demo data is live campus data.

Phase 1 gate: actual YOLO26 integration, preserved baseline and input/counting features, reproducible comparison, independent tracking and tested directional events, local-only footage, and documented test/benchmark limitations. Review results before Phase 2. Do not select the default model from assumed family performance.

## Phase 2: provenance, backend and independent cameras

Plan changes around backward-compatible APIs; do not redesign the student dashboard. Prioritize P0 explicit provenance before optional infrastructure.

1. Add source enums, observation/update timestamps, camera IDs, freshness and completeness. Distinguish live camera, recorded video, simulated, historical estimate, forecast, external and unavailable. Preserve unknown versus measured zero. Fix silent synthetic substitution and mixed/live labeling with small supporting UI changes.
2. Store verified physical/seating capacity separately from historical busyness; preserve unmodified observations and document aggregation semantics.
3. Introduce camera identities, scoped credentials, health/last-seen, independent processes, registration/pause and idempotent submissions. Start with non-overlapping zones; detect overlap rather than blindly summing counts.
4. Evaluate SQLAlchemy, PostgreSQL via `DATABASE_URL`, Alembic migrations and pooling, retaining SQLite for lightweight local use. Add building/floor/area/camera/reading/event/aggregate/forecast/seating/amenity/hours entities incrementally. Document and test migration/rollback/backups before moving existing data.
5. Prefer evaluating SSE for one-way occupancy delivery; compare with WebSockets against actual needs. Broadcast only committed updates, limit frequency, preserve selection and retain polling/reconnect fallback.
6. Verify API compatibility, concurrent writes, duplicate prevention, camera outages, missing data, migration and rollback, local SQLite and real-time reconnection.

Phase 2 gate: tested provenance and aggregation, safely handled outages, database/migration evidence appropriate to the deployment, and compatible read APIs. Production deployments and destructive migrations require explicit authorization. No production operation is part of this initial task.

## Phase 3: stylized interactive campus and student discovery

The detailed component hierarchy, layout/navigation, rendering boundaries and migration evaluation are in [ARCHITECTURE.md](ARCHITECTURE.md). These design decisions must precede frontend modification.

Implement incrementally:

1. Preserve the existing student shell, purple tokens, left campus/right panel, camera summary, scrollable list, percentages, legend and selected detail flow. Introduce typed API/state adapters without changing routes or backend field meanings.
2. Evaluate React/TypeScript/Vite and a scoped Tailwind layer. Prefer React Three Fiber/Three/Drei for the scene; avoid adding router/chart/query libraries without a concrete need. Keep the existing Python deployment usable and validate the eventual static-build artifact strategy.
3. Mount an optional 3D island in the existing map region. Render lightweight purple-tinted blocks/extrusions, readable roads/walkways, a stylized Thames River, subtle landscaping and light neutral terrain. Reuse existing relative `PLACES`/SVG layout and backend IDs; label geometry illustrative when precise data is absent. Photorealism and detailed architectural assets are out of scope.
4. Share one selection owner between scene and sidebar. Support bounded rotate/pan/zoom, reset, hover, click selection, touch and smooth focus. Keep camera state across occupancy refreshes and respect reduced motion.
5. Add rounded light labels with purple text, occupancy text/dots/badges, status/source/freshness indicators, restrained shadows and overlap handling. Green/orange/red/gray communicate status as accents; purple remains the dominant aesthetic.
6. Keep a keyboard-accessible independent list, explicit 2D mode, initialization/context-loss fallback and lower-quality rendering. Browser test list/map synchronization, labels, mobile gestures, error states and unsupported WebGL. Measure actual CPU-laptop/mobile rendering before making performance claims.
7. Add search/filters to both list and scene without erasing campus context. Extend floor inspection only for available reliable data. Add seating estimates only with verified capacity/reliable occupancy and explicit estimate/unknown states; do not equate every person with one occupied seat.
8. Add verified amenities/hours and comparison progressively. Do not infer actual acoustic noise from low occupancy. Keep forecast mode absent/unavailable until Phase 4 provides valid predictions.

Phase 3 gate: recognizable QuiteSpot identity, selectable stylized buildings, complete controls, synchronized sidebar, readable and explicitly sourced occupancy, usable fallback/mobile experience, measured performance and compatible APIs. This phase has not been implemented or tested in the initial integration.

## Phase 4: real history, forecasts and recommendations

Separate real observations from simulations and recordings before building training datasets. Collect quality/freshness/completeness, aggregate into documented intervals, handle camera outages and use chronological training/evaluation splits without future leakage.

Compare persistence/historical-average baselines with linear regression, random forest and XGBoost at 15/30/60-minute horizons. Record MAE, RMSE, bias and per-location/horizon results on real held-out observations. Store model version, generation time, uncertainty where meaningful and availability. Do not retrain per request or claim campus forecasting accuracy from synthetic data. With insufficient data, return experimental/unavailable status.

Extend details with honest historical analytics and predicted-versus-observed comparisons. Add a clearly labeled future 3D view with a return-to-current action and explicit missing forecasts. Build explainable recommendations using reliable availability, verified hours/amenities, valid distance and requested preferences; exclude closed/nonmatching locations and explain missing inputs. Never pass simulated occupancy to a live alert or recommend from unsupported certainty.

Phase 4 gate: reproducible evaluation, provenance-separated history, explicit unavailable forecasts, tested prediction API, labeled map mode and explainable ranking. No model-quality or recommendation result exists in this initial increment.

## Phase 5: personalization and administration

Preserve guest access. Evaluate an established identity provider, validated backend tokens, student/operator/admin roles, session and account deletion. Add consented preferences, favorites and opt-in alerts with cancellation, cooldowns and provenance checks. Expand the local admin interface for scoped camera/location configuration and benchmark/health diagnostics; retain local-only footage. Add validated changes and audit/export records without identifiable video.

Introduce visual zone/boundary/seat editing locally, with configuration validation. Verified campus metadata and approved access rules are prerequisites, not demonstration facts. Test authorization, configuration propagation, preference removal and alert behavior before claiming the phase complete.

## Phase 6: operational readiness

Expand deterministic unit/API/integration tests and optional hardware/model regressions. Add frontend selection/filter/forecast/reset/fallback/mobile tests when those components exist. Validate migrations, aggregation, forecasting, recommendations and auth against their actual contracts. Preserve ordinary test runs without webcams or large downloads.

Evaluate Docker/CI, reproducible dependency constraints, structured logs, meaningful readiness, camera health, durable offline buffering/retries, idempotency, retention, backup/recovery and resource monitoring. Keep YOLO/PyTorch outside the public web build. Add targeted CV/3D/ML/testing/privacy/deployment documentation when those systems are implemented. Production automation and deployments require explicit authorization; do not claim campus approval or production readiness without evidence.

## Review and reporting rules

For each increment, inspect existing behavior, scope a concrete plan, preserve reusable modules, implement and test the bounded change, update both requirement trackers, and report limitations before continuing. Preserve unrelated work. Do not commit, push, merge or deploy without explicit authorization. Do not perform destructive database migration.

Report implemented/partial/not-started/blocked features, actual changed files and dependencies, architectural decisions, tests passed/failed/skipped, real measurements, unmet acceptance criteria, manual checks and exact usage. “Verified” requires relevant evidence; code presence, mocks, demonstration charts and package imports are not substitutes for unperformed hardware, browser, performance or real-world validation.
