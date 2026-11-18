"""Give the local demo a public https link with a Cloudflare quick tunnel.

``cloudflared tunnel --url http://127.0.0.1:8000`` forwards a random
``https://<words>.trycloudflare.com`` address to this laptop. No account is
needed, and it works on campus Wi-Fi because the laptop only makes an outgoing
connection. The backend blocks the admin page and video stream for anything
arriving through the tunnel, so the public link only shows the student page.
"""

import re
import subprocess
import threading

URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
INSTALL_HINT = (
    "cloudflared is not installed. On Windows run: winget install Cloudflare.cloudflared "
    "(then open a new PowerShell window). On Mac: brew install cloudflared."
)

# The current public link, read by the backend's /api/share endpoint.
public_url = None


def find_url(line: str):
    """Return the trycloudflare.com link in one line of cloudflared's log, if any."""
    match = URL_PATTERN.search(line)
    return match.group(0) if match else None


class QuickTunnel:
    """Run cloudflared in the background and capture its public link."""

    def __init__(self, port: int = 8000, executable: str = "cloudflared"):
        self.command = [executable, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
        self.process = None
        self.url = None

    def start(self, timeout: float = 30.0) -> str:
        """Start the tunnel and return its URL, or raise RuntimeError."""
        global public_url
        try:
            self.process = subprocess.Popen(
                self.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
            )
        except FileNotFoundError as error:
            raise RuntimeError(INSTALL_HINT) from error

        found = threading.Event()

        def read_log():
            # Keep draining the log for the tunnel's lifetime so cloudflared never blocks on a full pipe.
            try:
                for line in self.process.stdout:
                    if self.url is None and (url := find_url(line)):
                        self.url = url
                        found.set()
            except (ValueError, OSError):
                pass  # The pipe was closed by stop().

        threading.Thread(target=read_log, name="cloudflared-log", daemon=True).start()
        if not found.wait(timeout):
            self.stop()
            raise RuntimeError(
                "cloudflared started but no public link appeared within "
                f"{timeout:.0f}s. Check the internet connection and try again."
            )
        public_url = self.url
        return self.url

    def stop(self):
        global public_url
        public_url = None
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.process is not None and self.process.stdout is not None:
            self.process.stdout.close()  # Release cloudflared's log pipe.
        self.process = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()
