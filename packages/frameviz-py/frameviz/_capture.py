"""Isolated browser rendering for screenshot and tutorial export."""
from __future__ import annotations

import atexit
from concurrent.futures import Future
from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Queue
from threading import Lock, Thread
from urllib.parse import parse_qsl, urlencode, urlsplit

from ._camera import camera_arguments, require_camera_v2

_CHROMIUM_HELP = (
    "Install the matching FrameViz wheel with the [capture] extra, "
    "then run python -m playwright install chromium."
)


class _Renderer:
    """Keep Playwright and its browser on the same worker thread."""

    def __init__(self):
        self.pid = os.getpid()
        self.requests = Queue()
        self.browser = None
        self.thread = Thread(target=self.run, name="FrameViz renderer", daemon=True)
        self.thread.start()

    def call(self, operation):
        future = Future()
        self.requests.put((operation, future))
        return future.result()

    def run(self):
        driver = None
        try:
            while (request := self.requests.get()) is not None:
                operation, future = request
                try:
                    if driver is None:
                        try:
                            from playwright.sync_api import sync_playwright
                        except ImportError as error:
                            raise RuntimeError(_CHROMIUM_HELP) from error
                        driver = sync_playwright().start()
                    if self.browser is None or not self.browser.is_connected():
                        self.browser = self.launch(driver)
                    future.set_result(operation(self.browser))
                except Exception as error:
                    future.set_exception(error)
        finally:
            if driver is not None:
                try:
                    if self.browser is not None:
                        self.browser.close()
                finally:
                    driver.stop()

    @staticmethod
    def launch(driver):
        options = {"headless": True, "args": [
            "--enable-automation", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        ]}
        try:
            return driver.chromium.launch(**options)
        except Exception as error:
            if "Executable doesn't exist" not in str(error):
                raise
            try:
                return driver.chromium.launch(channel="chrome", **options)
            except Exception as fallback:
                raise RuntimeError(_CHROMIUM_HELP) from fallback


_renderer = None
_renderer_lock = Lock()


def _render(operation):
    global _renderer
    with _renderer_lock:
        if _renderer is None or _renderer.pid != os.getpid():
            _renderer = _Renderer()
        renderer = _renderer
    return renderer.call(operation)


@atexit.register
def _close_renderer():
    if _renderer is not None and _renderer.pid == os.getpid():
        _renderer.requests.put(None)
        _renderer.thread.join(timeout=4)


def _dimension(value, name):
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 8192:
        raise ValueError(f"{name} must be an integer between 1 and 8192")
    return value


@contextmanager
def _capture_view(viz, camera_view=None, width=None, height=None):
    client = viz._client
    base, port = client._local_viewer_endpoint()
    require_camera_v2(client)
    options = {"capture_from": viz.view_id, "title": "FrameViz capture"}
    if width is not None:
        options["width"] = _dimension(width, "width")
    if height is not None:
        options["height"] = _dimension(height, "height")
    if camera_view is not None:
        options["camera_view"] = camera_arguments(**camera_view)
    prepared = viz._send_command("create_view", options)
    capture = prepared["view_id"]
    width, height = prepared["width"], prepared["height"]
    try:
        token = client._auth_token
        if not token:
            raise RuntimeError("The FrameViz client has no authenticated session for capture.")
        query = dict(parse_qsl(base.query))
        query.update({"capture": "1", "view_id": capture, "ws_port": str(port)})
        url = base._replace(query=urlencode(query)).geturl()
        yield url, token, width, height
    finally:
        try:
            client.send_command("destroy_view", {"view_id": capture, "_target": prepared["binding"]})
        except RuntimeError as exc:
            # Another client already removed our temporary View.
            if "ERR_VIEW_REBOUND" not in str(exc):
                raise


def _with_page(url, token, width, height, operation):
    def run(browser):
        from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout

        flags = browser.new_browser_cdp_session().send("Browser.getBrowserCommandLine")["arguments"]
        if not any(flag.split("=")[0] == "--headless" for flag in flags):
            raise RuntimeError("Capture requires confirmed headless Chromium")
        context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
        try:
            page = context.new_page()
            context.on("page", lambda other: other.close() if other != page else None)
            page.on("dialog", lambda dialog: dialog.dismiss())
            endpoint = urlsplit(url)
            origin = endpoint._replace(path="", query="", fragment="").geturl()
            page.add_init_script(
                "if (location.origin === " + json.dumps(origin) +
                " && location.pathname === " + json.dumps(endpoint.path or "/") +
                ") window.__FRAMEVIZ_AUTH_TOKEN__ = " + json.dumps(token) + ";"
            )
            page.goto(url, wait_until="load", timeout=15000)
            status = page.wait_for_function("""() => {
                if (document.documentElement.dataset.sceneReady !== 'true') return null;
                const status = window.__FRAMEVIZ_CORE__?.getRenderStatus();
                return status && (status.ready || status.failed.length) ? status : null;
            }""", timeout=30000).json_value()
            if status["failed"]:
                raise RuntimeError("FrameViz could not load model " + ", ".join(status["failed"]))
            page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            return operation(page)
        except BrowserTimeout:
            raise RuntimeError("FrameViz capture timed out waiting for the Viewer or scene resources.") from None
        except BrowserError as error:
            message = str(error).replace(url, "FrameViz Viewer").replace(token, "<session credential>")
            raise RuntimeError(f"FrameViz capture failed: {message}") from None
        finally:
            context.close()
    return _render(run)


def screenshot(viz, path=None, *, camera_view=None, width=None, height=None):
    with _capture_view(viz, camera_view, width, height) as (url, token, w, h):
        png = _with_page(url, token, w, h, lambda page: page.screenshot(type="png", animations="disabled"))
    if path is not None:
        Path(path).write_bytes(png)
    return png
