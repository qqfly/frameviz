"""Opt-in browser walkthrough of the two original applications and both backends."""
from contextlib import ExitStack, contextmanager
import html
import json
import os
from queue import Queue
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import urlencode

import pytest

from test_python_scene_tree import standalone, tree_viz
from test_standalone_viewer import ROOT, free_port


@contextmanager
def running(command, cwd, env, log_path, port):
    with log_path.open("w") as log:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(150):
                assert process.poll() is None, log_path.read_text()
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.2):
                        break
                except OSError:
                    time.sleep(.025)
            else:
                pytest.fail(log_path.read_text())
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=4)


@pytest.mark.skipif(os.environ.get("FRAMEVIZ_RUN_APP_EXAMPLES") != "1",
                    reason="Opt-in app walkthrough")
@pytest.mark.parametrize("app,language", [
    ("simple_slider", "python"), ("simple_slider", "cpp"),
    ("urdf_robot", "python"), ("urdf_robot", "cpp"),
])
def test_existing_app_slider_changes_the_real_scene(app, language, tree_viz, standalone, tmp_path, monkeypatch):
    from playwright.sync_api import expect, sync_playwright
    from websockets.exceptions import ConnectionClosed
    from websockets.sync.client import connect

    viz, info = tree_viz
    discovery = standalone[-1]
    root = ROOT / "examples/apps" / app
    slider_app = app == "simple_slider"
    business, vite_port = free_port(), free_port()
    token = secrets.token_urlsafe(24)
    env = dict(os.environ, HOME=str(tmp_path), FRAMEVIZ_DISCOVERY_PATH=str(discovery),
               SIMPLE_SLIDER_WS_PORT=str(business), URDF_ROBOT_WS_PORT=str(business),
               VITE_SIMPLE_SLIDER_BACKEND_WS_URL=f"ws://127.0.0.1:{business}",
               VITE_URDF_ROBOT_BACKEND_WS_URL=f"ws://127.0.0.1:{business}",
               FRAMEVIZ_AUTH_TOKEN=info["token"], FRAMEVIZ_BUSINESS_TOKEN=token,
               FRAMEVIZ_HOST=info["ws_url"])
    model = ROOT / "data/models/sample_robot"
    if language == "python":
        script = "backend_simple_slider.py" if slider_app else "backend_urdf.py"
        command = [sys.executable, "-u", str(root / "python" / script)]
        if not slider_app:
            command += ["--path", str(model)]
    else:
        binary = os.environ.get("FRAMEVIZ_CPP_SLIDER_APP" if slider_app else "FRAMEVIZ_CPP_ROBOT_APP")
        if not binary:
            pytest.fail("Supply the built C++ example backend")
        command = [binary, "--ui-port", str(business)]
        if slider_app:
            command += ["--frameviz-url", info["ws_url"]]
        else:
            command += ["--path", str(model)]

    with ExitStack() as stack:
        stack.enter_context(running(command, root, env, tmp_path / "backend.log", business))
        stack.enter_context(running([str(root / "node_modules/.bin/vite"), "--host", "127.0.0.1",
            "--port", str(vite_port), "--strictPort"], root, env, tmp_path / "vite.log", vite_port))
        with connect(f"ws://127.0.0.1:{business}", origin=f"http://127.0.0.1:{vite_port}") as rejected:
            with pytest.raises(TimeoutError):
                rejected.recv(timeout=.15)
            rejected.send(json.dumps({"name": "home", "args": {}}))
            with pytest.raises(ConnectionClosed) as error:
                rejected.recv(timeout=2)
            assert error.value.rcvd.code == 1008
        pw = stack.enter_context(sync_playwright())
        options = {"args": ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]}
        if os.environ.get("FRAMEVIZ_TEST_CHROME"):
            options["executable_path"] = os.environ["FRAMEVIZ_TEST_CHROME"]
        browser = pw.chromium.launch(**options)
        stack.callback(browser.close)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        fragment = urlencode({"token": info["token"], "business_token": token})
        app_url = f"http://127.0.0.1:{vite_port}/?ws_port={info['port']}#{fragment}"
        page.goto(app_url)
        expect(page.get_by_text("Backend: Connected", exact=True)).to_be_visible(timeout=15000)
        import frameviz as fv
        import math
        monkeypatch.setenv("FRAMEVIZ_DISCOVERY_PATH", str(discovery))
        names = ["simple_slider_viewer"] if slider_app else ["main_viewer", "collision_viewer"]
        connections = []
        def wait(fn):
            end = time.monotonic() + 14
            while time.monotonic() < end:
                if fn():
                    return
                page.wait_for_timeout(100)
            pytest.fail("Scene did not converge: " + (tmp_path / "backend.log").read_text()[-1200:])

        def viewers():
            return {v["viewer_name"]: v for v in viz._client.send_command("list_viewers")["viewers"]}
        wait(lambda: set(names) <= viewers().keys())
        viewer = viewers()[names[0]]
        query = {"scene_id": viewer["scene_id"]}
        for name in names:
            view = fv.connect(view_id=viewers()[name]["view_id"])
            stack.callback(view.close)
            connections.append(view)
        def snapshot(v):
            return viz._client.send_command("get_scene_snapshot", {"scene_id": v.scene_id})["objects"]
        def complete(v):
            objects = v.get_display_state()["objects"]
            if slider_app:
                return "Box:" in page.locator("footer").inner_text()
            meshes = [x["handle"] for x in objects if x["type"] == "loaded_mesh"]
            if len(meshes) != 7:
                return False
            states = v.get_model_status(meshes)
            return sorted(meshes) == sorted(states) and all(m["load_status"] == "ready" for m in states.values())
        wait(lambda: all(complete(v) for v in connections))
        def identities():
            return [(v.get_display_state()["binding_epoch"], sorted(o["handle"] for o in snapshot(v))) for v in connections]
        initial = identities()
        handles = ([page.locator("footer").inner_text().split("Box:")[-1].strip()] if slider_app else
                   [next(x["handle"] for x in v.get_display_state()["objects"] if x["name"] == "link_6") for v in connections])
        def read(stage):
            assert identities() == initial
            positions = [v.get_transform(h, space="world")["position"] for v, h in zip(connections, handles)]
            if stage:
                print(stage, initial, handles, positions, flush=True)
                page.screenshot(path=str(tmp_path / (stage + ".png")))
                if not slider_app:
                    assert math.dist(*positions) < .0001
            return positions
        page.wait_for_timeout(2250)
        start = read("initial")
        if slider_app:
            assert math.dist(connections[0].get_camera_pose()["eye"], [5,-6,5]) < .001
        def inspect_pixels():
            for panel in ([".viewer-container"] if slider_app else [".viewer-panel:nth-child(1)", ".viewer-panel:nth-child(2)"]):
                import base64
                png = page.locator(panel+" canvas").first.screenshot()
                count = page.evaluate("""async url => {
                    let img = new Image()
                    img.src = url
                    await img.decode()
                    let c = document.createElement('canvas')
                    c.width = img.width
                    c.height = img.height
                    let ctx = c.getContext('2d')
                    ctx.drawImage(img,0,0)
                    let pixels = ctx.getImageData(0,0,c.width,c.height).data
                    let n = 0
                    for (let i=0;i<pixels.length;i+=4)
                        if (Math.max(...pixels.slice(i,i+3))-Math.min(...pixels.slice(i,i+3))>25) ++n
                    return n
                }""", "data:image/png;base64,"+base64.b64encode(png).decode())
                print(panel, "colored pixels", count)
                assert count > 400
        inspect_pixels()
        page.set_viewport_size({"width": 960, "height": 640})
        page.wait_for_timeout(550)
        inspect_pixels()
        read("small")
        page.set_viewport_size({"width": 1280, "height": 800})
        page.wait_for_timeout(550)
        def box():
            return next(o for o in snapshot(connections[0]) if o["handle"] == handles[0])
        if slider_app:
            old_color = box()["color"]
        bar = page.locator('input[type="range"]').nth(0 if slider_app else 1)
        bb = bar.bounding_box()
        page.mouse.move(bb["x"] + .5*bb["width"], bb["y"] + bb["height"]*.5)
        page.mouse.down()
        page.mouse.move(bb["x"] + .70*bb["width"], bb["y"] + bb["height"]*.5, steps=5)
        page.mouse.up()
        wait(lambda: all(math.dist(a,b) > .05 for a,b in zip(start, read(None))))
        page.wait_for_timeout(450)
        if slider_app:
            page.locator('input[type=color]').fill("#aa2244")
            wait(lambda: box()["color"] != old_color)
        moved = read("moved")
        assert all(math.dist(a,b) > .05 for a,b in zip(start,moved))
        if slider_app:
            assert abs(start[0][0] - moved[0][0]) > .2
        page.locator("aside button").click()
        wait(lambda: all(math.dist(a,b)<.0001 for a,b in zip(start,read(None))))
        read("home")
        if slider_app:
            wait(lambda: box()["color"] == old_color)
        cameras = [v.get_camera_pose()["eye"] for v in connections]
        rect = page.locator(".viewer-container canvas").first.bounding_box()
        x, y = rect["x"] + .5*rect["width"], rect["y"] + .5*rect["height"]
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x+95,y+15,steps=8)
        page.mouse.up()
        page.wait_for_timeout(550)
        after = [v.get_camera_pose()["eye"] for v in connections]
        assert math.dist(after[0], cameras[0]) > .1 and after[1:] == cameras[1:]
        read("orbit")
        log_text = (tmp_path / "backend.log").read_text()
        assert "ERR_INVALID_ARGS" not in log_text and "monitor error" not in log_text
        if not slider_app:
            assert log_text.count("Initializing view role=" if language == "cpp" else "View updated: role=") == 2
        current = [box()] if slider_app else []
        if slider_app:
            import frameviz as fv

            monkeypatch.setenv("FRAMEVIZ_DISCOVERY_PATH", str(discovery))
            monkeypatch.delenv("FRAMEVIZ_AUTH_TOKEN", raising=False)
            monkeypatch.delenv("FRAMEVIZ_HOST", raising=False)
            attached = fv.connect(view_id=viewer["view_id"])
            try:
                handle = current[0]["handle"]
                if language == "cpp":
                    attached.set_transform(handle, position=[-.75, 0, .5])
                    state = viz._client.send_command("get_scene_snapshot", query)
                    assert next(o for o in state["objects"] if o["handle"] == handle)["pose"]["pos"] == [-.75, 0, .5]
                else:
                    events = Queue()
                    unsubscribe = attached.on_viewer_status(events.put)
                    assert attached.is_viewer_ready()

                    mirror = browser.new_page()
                    url = html.escape(attached.get_viewer_url(), quote=True)
                    mirror.set_content(f'<iframe src="{url}" width="800" height="600"></iframe>')
                    iframe = mirror.locator("iframe").element_handle().content_frame()
                    iframe.wait_for_function("(h) => window.__FRAMEVIZ_CORE__?.objects.has(h)", arg=handle)
                    with mirror.expect_event("framenavigated", predicate=lambda frame: frame == iframe):
                        iframe.evaluate("location.reload()")
                    iframe.wait_for_function("(h) => window.__FRAMEVIZ_CORE__?.objects.has(h)", arg=handle)
                    mirror.close()
                    assert attached.is_viewer_ready()

                    page.goto("about:blank")
                    binding = {"view_id": attached.view_id, "scene_id": viewer["scene_id"]}
                    assert events.get(timeout=5) == {**binding, "ready": False}
                    assert not attached.is_viewer_ready()
                    page.goto(app_url)
                    expect(page.get_by_text(f"View: {attached.view_id}", exact=True)).to_be_visible(timeout=15000)
                    expect(page.get_by_text(f"Scene: {viewer['scene_id']}", exact=True)).to_be_visible()
                    assert events.get(timeout=5) == {**binding, "ready": True}
                    assert attached.is_viewer_ready()
                    state = viz._client.send_command("get_scene_snapshot", query)
                    assert any(obj["handle"] == handle for obj in state["objects"])
                    unsubscribe()
            finally:
                attached.close()
