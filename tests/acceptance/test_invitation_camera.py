"""Timed invitations own their camera inputs even when the producer locks its View."""
import hashlib
import json
import math
import os
import select
import secrets
import socket
import socketserver
import threading
import signal
import subprocess
import time
from contextlib import contextmanager
from urllib.parse import parse_qsl, urlencode, urlsplit

import pytest
from playwright.sync_api import expect

from frameviz.client import FrameVizClient
from frameviz.viz import Viz
from test_inspection_ownership import browser
from test_scene_tree_browser import frames, wait_drawable
from test_standalone_viewer import BINARY, free_port


@pytest.fixture(params=["development", "application"])
def session(request, browser, tmp_path):
    mode = request.param
    app = mode == "application"
    key = secrets.token_hex(32) if app else ""
    port = free_port()
    record = tmp_path / "host.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith("FRAMEVIZ_")}
    env.update(HOME=str(tmp_path), FRAMEVIZ_HOME=str(tmp_path), FRAMEVIZ_DISCOVERY_PATH=str(record))
    if app:
        env["FRAMEVIZ_SHARE_KEY"] = key
    binary = os.getenv("FRAMEVIZ_TEST_STANDALONE", str(BINARY))
    with subprocess.Popen([binary, "--ws-port", str(port), "--http-port", "0", *(["--sharing", mode] if app else [])],
                          cwd=tmp_path, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        try:
            deadline = time.monotonic() + 10
            while not record.exists():
                assert proc.poll() is None and time.monotonic() < deadline
                time.sleep(.025)
            info = json.loads(record.read_text())
            assert info["pid"] == proc.pid and info["ws_url"] == f"ws://127.0.0.1:{port}"
            client = FrameVizClient(info["ws_url"], token=info["token"])
            client.connect()
            try:
                view = client.send_command("create_view", {})
                v = Viz(client, view["scene_id"], view["view_id"], owns_view=False)
                assert v.get_sharing_policy() == mode
                with browser.new_context(viewport={"width": 960, "height": 640}) as ctx:
                    ctx.set_default_timeout(6000)
                    yield v, key, ctx
            finally:
                client.close()
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=8) == 0


def grant(v, key):
    return v.share_readonly(address="127.0.0.1", ttl_seconds=120, manager_key=key)


def ready(page, h):
    page.wait_for_function("document.documentElement.dataset.sceneReady === 'true'")
    wait_drawable(page, h)


def tab(ctx, url, h, sent=None):
    page = ctx.new_page()
    if sent is not None:
        page.on("websocket", lambda ws: ws.on("framesent", lambda data: sent.append(json.loads(data)["type"])))
    assets = {}

    def record(res):
        if res.request.resource_type in ("script", "document"):
            assets[urlsplit(res.url).path] = hashlib.sha256(res.body()).hexdigest()

    page.on("response", record)
    page.goto(url)
    ready(page, h)
    print("resources", json.dumps(assets))
    page.remove_listener("response", record)
    return page


def camera(page):
    return page.evaluate("window.__FRAMEVIZ_CORE__.getCameraView()")


def stable(actual, initial):
    for field in ("eye", "target", "up"):
        drift = math.dist(actual[field], initial[field])
        print(field, "drift", drift)
        assert drift < 1e-7
    for field in ("projection", "clipping"):
        assert actual[field] == initial[field]


def drag(page, button="left"):
    page.mouse.move(395, 258)
    page.mouse.down(button=button)
    page.mouse.move(497, 313, steps=9)
    page.mouse.up(button=button)
    frames(page)


def measure(page):
    start = camera(page)
    drag(page)
    rotated = camera(page)
    page.mouse.wheel(0, -240)
    frames(page)
    zoomed = camera(page)
    cfg = page.evaluate("window.__FRAMEVIZ_CORE__.cameraController.getConfig()")
    pan = next((b for b, action in cfg["mouse_buttons"].items() if action == "pan"), "middle")
    drag(page, pan)
    end = camera(page)
    delta = [math.dist(start["eye"], rotated["eye"]), math.dist(rotated["eye"], zoomed["eye"]),
             math.dist(zoomed["target"], end["target"])]
    print("orbit zoom pan", delta, cfg["mouse_buttons"])
    assert min(delta) > .01
    # A pan translates both the eye and the target, without another orbit.
    for i in range(3):
        assert end["eye"][i] - zoomed["eye"][i] == pytest.approx(end["target"][i] - zoomed["target"][i])


def details(page):
    page.get_by_test_id("inspect-entry").click()
    page.get_by_test_id("inspect-search").fill("Station")
    page.get_by_test_id("inspect-tree").get_by_text("Station", exact=True).click(button="right")
    expect(page.get_by_test_id("inspect-details")).to_be_visible()
    return page.get_by_test_id("inspect-focus")


def lock(v):
    v.set_camera_controls(orbit_enabled=False, zoom_enabled=False, pan_enabled=False)
    v.enable_keyboard_shortcuts(False)


@pytest.mark.parametrize("mounted", [True, False])
def test_owner_lock_does_not_follow_guest(session, mounted, tmp_path):
    v, key, ctx = session
    h = v.add_box(name="Station", size=[.5, .4, .3])
    pose = (dict(reference_frame=h, position=[0, 0, 3], quaternion=[0, 0, 0, 1]) if mounted
            else dict(eye=[0, -3, 2], target=[0, 0, 0], up=[0, 0, 1]))
    v.set_camera_view(**pose, fov=42, clipping=[.025, 40])
    widget = v.add_widget("number", "Field", 0)
    events = []
    for kind in ("picked", "key_down", "transformed", "widget_changed"):
        v.on(kind, lambda data, k=kind: events.append(k))
    owner = tab(ctx, v.get_viewer_url(), h)
    invite = grant(v, key)
    early = tab(ctx, invite.url, h)
    lock(v)
    owner.wait_for_function("!window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")
    sent = []
    late = tab(ctx, invite.url, h, sent)
    source = v.get_camera_view()
    original = camera(owner)
    for page in (early, late):
        snap = camera(page)
        assert snap["eye"] == pytest.approx(original["eye"], abs=1e-6)
        assert snap["projection"]["fov"] == 42 and snap["clipping"] == [.025, 40]
    measure(early)
    peer = camera(early)
    measure(late)
    late.mouse.click(460, 300)
    late.keyboard.press("Control+1")
    late.wait_for_function("Math.abs(window.__FRAMEVIZ_CORE__.getCameraView().eye[0] - 1.5) < 1e-5")
    before = camera(late)
    focus = details(late)
    expect(focus).to_be_enabled()
    late.screenshot(path=tmp_path / "before-focus.png")
    focus.click()
    late.wait_for_function("e => Math.abs(window.__FRAMEVIZ_CORE__.getCameraView().eye[0]-e)>.05",
                           arg=before["eye"][0])
    late.wait_for_function("!window.__FRAMEVIZ_CORE__.cameraController.animationFrame")
    print("focus", math.dist(before["eye"], camera(late)["eye"]))
    late.screenshot(path=tmp_path / "after-focus.png")
    stable(camera(early), peer)
    stable(camera(owner), original)
    stable(v.get_camera_view(), source)
    print("visitor frames", sent, "events", events)
    assert sent == ["auth"] and not events
    assert (v.get_camera_view(frame="reference")["reference_frame"] == h) == mounted
    early.reload()
    ready(early, h)
    assert camera(early)["eye"] == pytest.approx(original["eye"], abs=1e-6)
    measure(early)
    v.set_camera_controls(orbit_enabled=True, zoom_enabled=True, pan_enabled=True)
    v.enable_keyboard_shortcuts(True)
    owner.wait_for_function("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")
    measure(early)
    field = owner.get_by_role("spinbutton", name="Field")
    field.fill("4")
    field.press("Enter")
    owner.mouse.click(475, 310)
    owner.keyboard.press("q")
    frames(owner)
    assert v.get_widget_value(widget) == 4 and "key_down" in events
    print("owner", events, "field", v.get_widget_value(widget))


def test_zero_speeds_and_mapping_are_local_to_owner(session):
    v, key, ctx = session
    h = v.add_box(name="Station")
    v.set_camera_controls(rotate_sensitivity=0, pan_sensitivity=0, zoom_sensitivity=0,
                          mouse_buttons=dict(left="none", middle="none", right="none"))
    v.enable_keyboard_shortcuts(False)
    owner = tab(ctx, v.get_viewer_url(), h)
    page = tab(ctx, grant(v, key).url, h)
    original = camera(owner)
    drag(owner)
    owner.mouse.wheel(0, -240)
    frames(owner)
    stable(camera(owner), original)
    measure(page)
    assert page.evaluate("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")
    v.enable_keyboard_shortcuts(True)
    v.enable_keyboard_shortcuts(False)
    wait_drawable(page, v.add_box())
    assert page.evaluate("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")
    assert not owner.evaluate("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")


@contextmanager
def transport(url, rejoin_delay=0):
    """Disconnect just one real Viewer socket without stopping the Host."""
    sockets = []

    class Forward(socketserver.BaseRequestHandler):
        def handle(self):
            try:
                if sockets and rejoin_delay:
                    time.sleep(rejoin_delay)
                with socket.create_connection(("127.0.0.1", urlsplit(url).port)) as host:
                    connections = [self.request, host]
                    sockets.append(self.request)
                    while True:
                        for source in select.select(connections, [], [])[0]:
                            data = source.recv(65536)
                            if not data:
                                return
                            (host if source is self.request else self.request).sendall(data)
            except OSError:
                pass  # The test deliberately breaks this socket.

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Forward) as proxy:
        proxy.daemon_threads = True
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        uri = urlsplit(url)
        args = dict(parse_qsl(uri.query))
        args["ws_port"] = proxy.server_address[1]

        def interrupt(page):
            sockets[-1].shutdown(socket.SHUT_RDWR)
            page.wait_for_function("document.documentElement.dataset.sceneReady === 'false'")
            assert not page.get_by_test_id("inspect-entry").is_visible()
            assert not page.get_by_test_id("inspect-details").is_visible()
        try:
            yield uri._replace(query=urlencode(args)).geturl(), interrupt
        finally:
            proxy.shutdown()
            thread.join()


def test_reconnect_reauthenticates_before_restoring_pose(session):
    v, key, ctx = session
    h = v.add_box(name="Station")
    v.set_camera_view(reference_frame=h, position=[0, 0, 3], quaternion=[0, 0, 0, 1])
    lock(v)
    invite = grant(v, key)
    with transport(invite.url) as (url, interrupt):
        p = tab(ctx, url, h)
        measure(p)
        chosen = camera(p)
        expect(details(p)).to_be_enabled()
        interrupt(p)
        v.remove(h)
        new = v.add_box(name="Replacement")
        ready(p, new)
        stable(camera(p), chosen)
        assert not p.evaluate("h=>window.__FRAMEVIZ_CORE__.objects.has(h)", h)
        assert not p.get_by_test_id("inspect-details").is_visible()
        measure(p)
        # A different invitation to the same View must not inherit the pose.
        other = grant(v, key)
        interrupt(p)
        p.evaluate("hash=>history.replaceState(null,'','#'+hash)", urlsplit(other.url).fragment)
        ready(p, new)
        stable(camera(p), v.get_camera_view())
        measure(p)
        assert v.revoke_share(other.id, manager_key=key)
        p.wait_for_function("document.documentElement.dataset.sceneReady === 'false'")
        assert not p.get_by_test_id("inspect-entry").is_visible()
        assert not p.locator("#reconnect").is_visible()


def test_reconnect_prefers_source_for_unmoved_or_incompatible_camera(session):
    v, key, ctx = session
    h = v.add_box(name="Station")
    v.set_camera_view(eye=[0, -3, 2], target=[0, 0, 0], up=[0, 0, 1])
    lock(v)
    with transport(grant(v, key).url) as (url, interrupt):
        p = tab(ctx, url, h)
        frames(p)
        for index, change in enumerate([dict(eye=[0, -5, 3], target=[0, 0, 0], up=[0, 0, 1]),
                                        dict(clipping=[.1, 50]), dict(fov=36)]):
            if index:
                measure(p)
            interrupt(p)
            v.set_camera_view(**change)
            p.locator("#reconnect").click()
            ready(p, h)
            stable(camera(p), v.get_camera_view())
        measure(p)
        v.attach_scene(v.scene_id)
        p.wait_for_function("document.documentElement.dataset.sceneReady === 'false'")
        assert not p.get_by_test_id("inspect-entry").is_visible()
        assert not p.locator("#reconnect").is_visible()


def test_legacy_lan_keeps_owner_controls(browser, tmp_path, monkeypatch):
    import test_lan_viewer as lan
    monkeypatch.setattr(lan, "BINARY", os.getenv("FRAMEVIZ_TEST_STANDALONE", str(BINARY)))
    with lan.lan_host(tmp_path) as (v, _, _), browser.new_context() as ctx:
        h = v.add_box(name="Station")
        lock(v)
        p = tab(ctx, v.get_lan_view_link(), h)
        assert not p.evaluate("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")
        config = p.evaluate("window.__FRAMEVIZ_CORE__.cameraController.getConfig()")
        assert not any(config[k] for k in ("orbit_enabled", "pan_enabled", "zoom_enabled"))
        v.enable_keyboard_shortcuts(True)
        p.wait_for_function("window.__FRAMEVIZ_CORE__.areKeyboardShortcutsEnabled()")


@pytest.mark.parametrize("projection", [
    {"type": "pinhole", "fx": 600, "fy": 605, "cx": 318, "cy": 236,
     "image_size": [640, 480], "distortion": [.12, 0, 0, 0, 0]},
    {"type": "orthographic", "ortho_height": 2},
])
def test_special_projection_reconnect_uses_new_snapshot(session, projection):
    v, key, ctx = session
    h = v.add_box(name="Station")
    v.set_camera_view(reference_frame=h, position=[0, 0, 2], quaternion=[0, 0, 0, 1],
                      projection=projection, clipping=[.2, 8])
    lock(v)
    with transport(grant(v, key).url) as (url, interrupt):
        page = tab(ctx, url, h)
        initial = v.get_camera_view()
        stable(camera(page), initial)
        drag(page)
        assert math.dist(camera(page)["eye"], initial["eye"]) > .1
        page.mouse.wheel(0, -240)
        frames(page)
        if projection["type"] == "orthographic":
            assert camera(page)["projection"]["ortho_height"] != 2
        else:
            assert camera(page)["projection"] == projection
            assert math.dist(camera(page)["target"], camera(page)["eye"]) != pytest.approx(1)
        interrupt(page)
        ready(page, h)
        stable(camera(page), initial)
        assert v.get_camera_view(frame="reference")["reference_frame"] == h


def test_expired_guest_loses_inspection_and_pose(session):
    v, key, ctx = session
    h = v.add_box(name="Station")
    lock(v)
    survivor = grant(v, key)
    short = v.share_readonly(address="127.0.0.1", ttl_seconds=6, manager_key=key)
    page = tab(ctx, short.url, h)
    initial = camera(page)
    measure(page)
    expect(details(page)).to_be_enabled()
    page.wait_for_function("document.documentElement.dataset.sceneReady === 'false'", timeout=9000)
    assert not page.get_by_test_id("inspect-details").is_visible()
    assert not page.get_by_test_id("inspect-entry").is_visible()
    assert not page.locator("#reconnect").is_visible()
    # Only the fragment differs for the same View. A fragment navigation must
    # not silently reactivate a terminated session. Start a new document.
    page.goto(survivor.url)
    assert page.evaluate("document.documentElement.dataset.sceneReady === 'false'")
    page.reload()
    ready(page, h)
    stable(camera(page), initial)
    assert not page.get_by_test_id("inspect-details").is_visible()


def test_long_interruption_drops_pose(session):
    v, key, ctx = session
    h = v.add_box(name="Station")
    with transport(grant(v, key).url, rejoin_delay=15.5) as (url, interrupt):
        p = tab(ctx, url, h)
        initial = camera(p)
        measure(p)
        start = time.monotonic()
        interrupt(p)
        new = v.add_box(name="Later")
        p.wait_for_function("document.documentElement.dataset.sceneReady === 'true'", timeout=25000)
        wait_drawable(p, new)
        elapsed = time.monotonic() - start
        print("rejoin seconds", elapsed)
        assert elapsed >= 15
        stable(camera(p), initial)
