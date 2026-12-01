# Quiet Spot

**Live study-space busyness for Western University, powered by computer vision.**

Built at the WDS Xcelerate hackathon (Nov 2026) by **Nick Blumas** and **[Jacob Tran](https://github.com/JacobTran21)**.

Finding a quiet place to study on campus usually means walking from building to building. Quiet Spot puts a camera on a study space, counts the people in it with YOLO, and shows how busy each building is on a live campus map that anyone can open on their phone.

<!-- Add a screenshot or GIF of the campus map here, e.g. ![Campus map](docs/map.png) -->

## How it works

```
Camera laptop                                        Any phone or browser
webcam / clip -> YOLO11 -> people count  --->  FastAPI + SQLite  --->  campus map
            (counting zones, smoothing)        stores counts only      % busy by building and floor
```

- **Private by design.** Video never leaves the camera laptop. The server only receives a number and a timestamp, so no footage or identities are stored.
- **Detection.** YOLO11 finds people in each frame. Overlapping duplicate boxes are removed, and wide shots are scanned in tiles so people far from the camera still get picked up.
- **Counting zones.** A clip can come with a zones file that marks the actual study areas, so reflections, glass and other floors aren't counted.
- **Steady numbers.** Raw counts flicker from frame to frame, so the published count is a rolling median of the last 31 frames, sent every 3 seconds.
- **% busy.** Each area is scored against the busiest it has been over the last two weeks: Quiet, Moderate or Busy. A building's score is the average of its areas.
- **Hosting.** The map and API run on Render. Camera laptops push counts up with a secret key, and the hosted site needs no YOLO or PyTorch, so deploys stay fast.

Buildings without a camera show clearly labelled simulated data, so the map is usable during a demo.

## Who built what

| Nick | Jacob |
| --- | --- |
| Front end: campus map and admin camera page | Original camera pipeline and app structure |
| FastAPI + SQLite backend and API | YOLO person detection and crowd-level classifier |
| Publisher that streams counts to the hosted site | OpenCV dashboard window |
| Counting zones, tiled detection and duplicate removal | USB camera support, GPU inference with CPU fallback |
| Rolling-median smoother with unit tests | Configurable YOLO26 support |
| Render deployment and phone link | |

## Tech stack

Python, Ultralytics YOLO11, OpenCV, FastAPI, SQLite, HTML/CSS/JavaScript, Render, Cloudflare Tunnel, unittest

## Run it locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Webcam demo with the map at http://localhost:8000 and the admin page at /detect.html
python app.py --serve --area test --no-window

# No webcam? Count people in the included clip instead
python app.py --serve --area test2 --no-window --video demo_videos/library.mp4
```

The first run downloads the YOLO11 weights. Full options, cloud setup and troubleshooting are in [RUNNING.md](RUNNING.md), and the API is described in [BACKEND.md](BACKEND.md).

## Tests

No webcam or model download needed:

```bash
pip install httpx
python -m unittest discover -s tests -v
```

## What we learned

- **Model output isn't a product.** Getting YOLO to detect people took an afternoon. Turning flickering detections into a number people trust took most of the hackathon.
- **Live hosting is harder than localhost.** Splitting the work so the heavy model stays on the camera laptop and the website stays light was what made the hosted version work.
- **Ship end to end first.** A rough version working from camera to phone beat a perfect detector with nothing to show it on.

## Limitations

- Accuracy hasn't been formally evaluated on labelled footage yet. In our demo clip, counting zones counted 7 of 7 people correctly.
- Hourly "typical busyness" values are simulated, not forecasts.
- The hosted site is on Render's free tier, so it sleeps when unused and may take up to a minute to wake.
