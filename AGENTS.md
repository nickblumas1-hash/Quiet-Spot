# QuiteSpot development instructions

## Scope and phase boundaries

- Read `DEVELOPMENT_ROADMAP.md`, `FUNCTIONAL_REQUIREMENTS.md`, `NON_FUNCTIONAL_REQUIREMENTS.md`, and `ARCHITECTURE.md` before changing architecture.
- The initial V2 task covers the repository audit, documentation, and configurable YOLO26 integration only. Keep `yolo11n.pt` as the baseline/default until measured accuracy and performance justify a change.
- Stop for review after the initial integration. Do not start tracking, entrance/exit counting, PostgreSQL migration, 3D implementation, or predictive ML as part of that task.
- During Phases 1 and 2, preserve the student layout and interactions. Small corrections to misleading data labels are allowed; a student redesign belongs to Phase 3.
- Preserve uncommitted user work. Do not commit, push, merge, deploy, or perform destructive database changes without explicit user authorization.

## Existing contracts

- Keep `app.py` CLI options and existing FastAPI routes/response fields backward compatible. Add new data fields rather than removing existing ones.
- Keep `requirements-web.txt` independent of local computer vision dependencies. Render must not import YOLO, OpenCV, or PyTorch to serve the dashboard.
- Keep Windows and Python 3.12 compatibility in mind. Identify the actual test interpreter; do not claim validation on an untested Python version, camera, or GPU.
- Prefer small changes to the existing camera, detector, zone/tile, duplicate suppression, smoothing, publisher, and SQLite components.
- Model initialization stays lazy: CLI help and invalid arguments must not load weights or open a camera. Keep custom local weights supported.

## Data integrity, security, and privacy

- Label simulated, demonstration/prerecorded, estimated, and predicted information wherever it is presented. Server connectivity is not evidence that displayed occupancy is live.
- A recently posted reading can originate from a prerecorded clip. Do not infer actual live capture from the existing API's `live` flag.
- Existing capacity numbers are configuration/simulation inputs, not audited seats. Do not present available seats or ML forecasts without implementing and validating their data sources.
- Process video locally. Only anonymous counts, confidence, and timestamps go to the public cloud; local administrative JPEG streams must remain private.
- Never add facial recognition, persistent personal identifiers, or appearance embeddings. Future tracking IDs must be temporary and camera-local.
- Keep secrets in environment variables. Do not log keys, put them in documentation, or inspect private credentials unnecessarily.
- Preserve default loopback admin binding, public-route restrictions, and cloud write-key checks. Direct LAN exposure is not authenticated by those proxy-based restrictions.

## Required Phase 3 art direction (planning now)

- Use Option A: a stylized, lightweight interactive 3D campus. Simplified extrusions, softened blocks, basic roofs, roads/walkways, a stylized Thames River, and restrained landscaping are sufficient.
- Preserve the Western-inspired purple identity (`#4F2683` is the current primary), light neutral/lavender surfaces, campus visualization left, buildings/details right, mobile usability, and existing information hierarchy.
- Use purple building materials and purple hover/selection. Green/orange/red mean Quiet/Moderate/Busy; gray means unavailable. Status colors are accents with readable text, not the base color of the entire campus.
- Provide rotate, pan, zoom, reset, hover, map/sidebar selection synchronization, smooth selected-building focus, rounded readable labels, and a keyboard-usable list plus 2D/non-WebGL fallback.
- Keep stable backend building IDs and occupancy/selection logic independent of geometry so detailed assets can be added later.
- Evaluate React, TypeScript, and Tailwind incrementally; do not let migration or detailed assets block usable functionality. No photorealism, digital twin, neon effects, or generic blue redesign.

## Validation and reporting

- Run the existing suite before significant work and after relevant changes: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` (or `python -m unittest discover -s tests -v` in the active environment).
- Tests use `unittest`; pytest is not required. Backend integration tests also need `httpx` available alongside the application requirements.
- Use mocks for camera/model failure and argument propagation tests. Keep hardware/download smoke checks separate from the deterministic suite.
- Run appropriate focused tests, then one full regression run. Do not invent ground truth, benchmarks, speed improvements, accuracy, or pass counts.
- Requirement status values are: Not started, In progress, Partially implemented, Implemented, Verified, Blocked. Use Verified only for the explicitly tested acceptance criteria; state what remains manual or hardware-dependent.
- Update the trackers and report files changed, dependency changes, actual tests, limitations, usage, and the next review gate at the end of an increment.
