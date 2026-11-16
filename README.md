# Xcelerate

## Local webcam person detection

Install the computer vision dependencies, then start the preview:

```powershell
python -m pip install -r requirements.txt
python app.py
```

The app loads pretrained YOLO11n once, opens the default webcam (index `0`), and
detects people in each frame. Red bounding boxes outline people, with confidence labels.
The preview also displays the current people count and crowd level. Counts are
computed independently for each frame; they do not track unique visitors or
accumulate over time.
Only people with confidence of at least `0.5` are displayed; other object classes
are ignored. Press **Q**, **Escape**, or close the window to stop. **Ctrl+C** in the
terminal also stops it. The camera and preview windows are released on exit,
including when startup or frame capture fails.

To choose a different webcam, run `python app.py --camera 1`. If the camera cannot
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

This local preview runs independently of the browser camera and backend. See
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

Run automated filtering, counting, classification, annotation, camera lifecycle, and preview checks without
a webcam or model download:

```powershell
python -m unittest discover -s tests -v
```
