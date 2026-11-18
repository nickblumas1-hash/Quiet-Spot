"""Send live people counts to the Quiet Spot backend without slowing the camera loop."""

import json
import threading
import time
import urllib.error
import urllib.request

from config.settings import API_URL, PUBLISH_INTERVAL_S


def fetch_areas(api_url: str = API_URL, timeout: float = 3.0) -> list[dict]:
    """Return the backend's study areas, or raise RuntimeError if it is unreachable."""
    try:
        with urllib.request.urlopen(f"{api_url.rstrip('/')}/api/areas", timeout=timeout) as response:
            return json.load(response)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise RuntimeError(
            f"Cannot reach the backend at {api_url}. Start it with "
            "'uvicorn backend.main:app --reload' or run app.py with --serve. "
            f"Details: {error}"
        ) from error


class CountPublisher:
    """Post the latest count for one area every few seconds from a background thread.

    The camera loop calls ``update()`` every frame; it only stores numbers, so a
    slow or offline backend never stalls the video. ``status`` describes the last
    send attempt for the on-screen overlay.
    """

    def __init__(self, area_id: str, api_url: str = API_URL,
                 interval: float = PUBLISH_INTERVAL_S, timeout: float = 2.0, api_key: str | None = None):
        if not area_id:
            raise ValueError("An area id is required to publish counts.")
        if interval <= 0:
            raise ValueError("Publish interval must be positive.")
        self.area_id = area_id
        self.url = f"{api_url.rstrip('/')}/api/areas/{area_id}/readings"
        self.interval = interval
        self.timeout = timeout
        self.api_key = api_key  # sent as X-QS-Key when posting to a public host like Render
        self._lock = threading.Lock()
        self._latest = None  # (count, avg_confidence) waiting to be sent
        self._stop = threading.Event()
        self._thread = None
        self.sent = 0
        self.last_sent_at = None
        self.last_error = None

    def update(self, count: int, avg_confidence: float | None = None):
        """Record the newest count; the background thread sends it on its next tick."""
        with self._lock:
            self._latest = (count, avg_confidence)

    def send_once(self) -> bool:
        """Send the newest count now. Returns True on success; never raises."""
        with self._lock:
            latest = self._latest
        if latest is None:
            return False
        count, avg_confidence = latest
        body = {"count": count}
        if avg_confidence is not None:
            body["avg_conf"] = round(min(1.0, max(0.0, avg_confidence)), 3)
        request = urllib.request.Request(
            self.url, data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", **({"X-QS-Key": self.api_key} if self.api_key else {})},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                response.read()
            self.sent += 1
            self.last_sent_at = time.monotonic()
            self.last_error = None
            return True
        except urllib.error.HTTPError as error:
            self.last_error = "unknown area" if error.code == 404 else f"HTTP {error.code}"
        except (urllib.error.URLError, OSError) as error:
            self.last_error = "backend offline"
        return False

    @property
    def status(self) -> str:
        """One line for the video overlay."""
        if self.last_error:
            return f"Not publishing ({self.last_error})"
        if self.last_sent_at is None:
            return f"Publishing to {self.area_id}..."
        ago = time.monotonic() - self.last_sent_at
        return f"Live -> {self.area_id} (sent {ago:.0f}s ago)"

    def _run(self):
        # Send immediately, then once per interval until stopped.
        while not self._stop.is_set():
            self.send_once()
            self._stop.wait(self.interval)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="count-publisher", daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.timeout + 1)
            self._thread = None

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()


def start_backend_in_background(host: str = "127.0.0.1", port: int = 8000):
    """Run the FastAPI backend in a daemon thread so one command starts the whole demo."""
    import uvicorn  # Imported lazily: only needed with --serve.

    from backend.main import app

    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, name="backend", daemon=True)
    thread.start()
    # Wait briefly for the server to accept connections before the camera starts publishing.
    deadline = time.monotonic() + 10
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError(f"Backend failed to start on {host}:{port} (is the port already in use?).")
    return server


class PublisherGroup:
    """Send the same counts to several backends (the laptop's own and a cloud copy).

    Looks like one CountPublisher to the camera loop; the overlay shows the first
    (local) publisher's status.
    """

    def __init__(self, publishers):
        if not publishers:
            raise ValueError("PublisherGroup needs at least one publisher.")
        self.publishers = list(publishers)

    def start(self):
        for p in self.publishers:
            p.start()
        return self

    def stop(self):
        for p in self.publishers:
            p.stop()

    def update(self, count, avg_confidence=None):
        for p in self.publishers:
            p.update(count, avg_confidence)

    @property
    def status(self):
        return self.publishers[0].status

    @property
    def last_error(self):
        return self.publishers[0].last_error
