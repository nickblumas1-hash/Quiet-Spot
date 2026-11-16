# Xcelerate

## Local webcam preview

Install the computer vision dependencies, then start the preview:

```powershell
python -m pip install -r requirements.txt
python app.py
```

The preview opens the default webcam (index `0`) and displays continuous live
footage. Press **Q**, **Escape**, or close the window to stop. **Ctrl+C** in the
terminal also stops it. The camera and preview windows are released on exit,
including when startup or frame capture fails.

To choose a different webcam, run `python app.py --camera 1`. If the camera cannot
open, check the connection, OS camera permissions, and other apps using it.

This local preview runs independently of the browser camera and backend. See
[BACKEND.md](BACKEND.md) for the web application setup.

## Phase 2 - Webcam functionality

- [x] Implement `CameraHandler` class
- [x] Connect to default webcam
- [x] Display continuous live footage
- [x] Add proper camera cleanup

Run automated camera lifecycle and preview checks without a webcam:

```powershell
python -m unittest discover -s tests -v
```
