"""One authenticated loopback page. Network handlers never touch Viz."""
import json
import math
import os
from collections import deque
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files


class Page:
    def __init__(self, data):
        self.private_link = None
        self.commands = deque()
        self.lock = threading.Lock()
        self.generation = 0
        self.state = {}
        self.last = None
        self.token = secrets.token_hex(24)
        self.count = len(data["t"])
        self.data = json.dumps(data, allow_nan=False).encode()
        self.html = files(__package__).joinpath("index.html").read_bytes()

    def exchange(self, state):
        # Taking a command commits it to the show thread. Refresh invalidates
        # only work still in the queue, never an already running callback.
        with self.lock:
            self.state = state
            return self.commands.popleft() if self.commands else None

    def __enter__(self):
        page = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def setup(self):
                super().setup()
                self.connection.settimeout(3)

            def reply(self, body, mime):
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Frame-Options", "DENY")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path != "/" or self.headers.get("Host") != host:
                    return self.send_error(404)
                self.reply(page.html, "text/html; charset=utf-8")

            def do_POST(self):
                if (self.path != "/api" or self.headers.get("Host") != host or
                        self.headers.get("Origin") != origin or
                        self.headers.get("X-Session") != page.token):
                    return self.send_error(403)
                try:
                    size = int(self.headers["Content-Length"])
                    if not 0 < size <= 1024:
                        raise ValueError
                    message = json.loads(self.rfile.read(size))
                    op = message["op"]
                    if op not in ("init", "state", "seek", "step", "play", "pause", "toggle", "rate", "close"):
                        raise ValueError
                    if op in ("seek", "step", "play", "rate"):
                        v = message["i"]
                        if op == "seek" and (type(v) is not int or not 0 <= v < page.count):
                            raise ValueError
                        if op == "step" and (type(v) is not int or abs(v) != 1):
                            raise ValueError
                        if op in ("play", "rate") and (type(v) not in (int, float) or v <= 0 or not math.isfinite(v)):
                            raise ValueError
                    generation = message["generation"]
                    if type(generation) is not int or generation <= 0:
                        raise ValueError
                    with page.lock:
                        if op == "init" and generation > page.generation:
                            page.commands.clear()
                            if page.generation:
                                page.commands.append({"op": "pause"})
                                page.state = {}
                            page.generation = generation
                            body = page.data
                        elif op == "init" or generation != page.generation:
                            body = b'{"expired":true}'
                        else:
                            if op != "state":
                                if len(page.commands) >= 128:
                                    raise ValueError
                                page.commands.append(message)
                            body = json.dumps(page.state).encode()
                        if generation == page.generation:
                            page.last = time.monotonic()
                    self.reply(body, "application/json")
                except (TypeError, OverflowError, KeyError, ValueError):
                    self.send_error(400)
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        host = "127.0.0.1:" + str(self.server.server_port)
        origin = "http://" + host
        self.url = origin + "/#" + self.token
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,))
        self.thread.start()
        return self

    def launch(self):
        launcher = os.getenv("FRAMEVIZ_TOOLS_BROWSER")
        if launcher:
            try:
                ok = subprocess.run([launcher, self.url], timeout=10).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        elif sys.platform == "linux" and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
            # Keep the bearer URL out of SSH transcripts, CI output and process logs.
            self.private_link = tempfile.NamedTemporaryFile(mode="w", prefix="frameviz-timeline-")
            self.private_link.write(self.url + "\n")
            self.private_link.flush()
            if sys.stderr:
                print("Timeline private link file:", self.private_link.name,
                      "(forward Timeline, HTTP and WebSocket ports within 120 s)", file=sys.stderr, flush=True)
            return
        else:
            ok = webbrowser.open(self.url)
        if not ok:
            raise RuntimeError("Cannot open Timeline browser")

    def __exit__(self, *args):
        if self.private_link is not None:
            self.private_link.close()
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
