"""Keyboard and pointer ownership on a real standalone Host with a second writer."""
import os
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

from frameviz.client import FrameVizClient
from frameviz.viz import Viz
from test_python_scene_tree import standalone, tree_viz
from test_scene_tree_browser import frames, screen, wait_drawable
from test_standalone_viewer import free_port


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.getenv("FRAMEVIZ_TEST_CHROME"),
                               args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        try:
            yield b
        finally:
            b.close()


POINT = [.35, 0, 0]


def box(v, **kwargs):
    return v.add_box(position=POINT, size=[.6, .5, .4], name="Part", **kwargs)


@pytest.fixture
def scene(tree_viz, browser):
    v, info = tree_viz
    writer = FrameVizClient(info["ws_url"], token=info["token"])
    writer.connect()
    other = Viz(writer, v.scene_id, v.view_id, owns_view=False)
    v.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
    v.set_pick_config(enabled=True, mode="object", ctrl_modifier=False, button=0)
    h = box(v, parent=v.add_node(name="Cell"))
    events, errors = [], []
    for kind in ("key_down", "picked", "transformed"):
        v.on(kind, lambda data, k=kind: events.append((k, data.get("key") or data.get("handle"))))
    context = browser.new_context(viewport={"width": 1100, "height": 720})
    try:
        pages = []
        for _ in range(2):
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{info['viewer_url']}?view_id={v.view_id}&ws_port={info['port']}#token={info['token']}")
            wait_drawable(page, h)
            pages.append(page)
        pages[0].bring_to_front()
        yield other, h, *pages, events
        assert not errors
    finally:
        context.close()
        writer.close()


def expect_business(events, expected):
    end = time.monotonic() + 3
    while expected not in events and time.monotonic() < end:
        time.sleep(.01)
    assert events == [expected]


def enter(p, h):
    ui = p.get_by_test_id
    ui("inspect-entry").click()
    ui("inspect-pick").click()
    p.mouse.click(*screen(p, POINT))
    expect(ui("inspect-details")).to_be_hidden()
    ui("inspect-quick").click()
    expect(ui("handle")).to_have_text(h)


def state(p):
    frames(p)
    return p.evaluate("""() => {
      const core = window.__FRAMEVIZ_CORE__;
      return [core.getCameraView(), core.renderModeManager.getCurrentMode()];
    }""")


@pytest.mark.parametrize("action,key", [("axis", "Escape"), ("fold", "Escape"), ("fold", "w"),
                                        ("fold", "Space"), ("fold", "Control+3"),
                                        ("rename", "Escape"), ("delete", "Escape")])
def test_after_dom_update(scene, action, key):
    v, h, p, q, events = scene
    ui = p.get_by_test_id
    enter(p, h)
    original = state(p), state(q)
    if action == "axis":
        assert ui("orientation").evaluate("el=>getComputedStyle(el).pointerEvents")== "none"
        r=ui("orientation").bounding_box()
        p.mouse.click(r["x"]+40,r["y"]+40)
    elif action == "delete":
        p.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:async()=>{}}})")
        ui("inspect-copy").click()
        v.remove(h)
        expect(ui("inspect-details")).to_be_hidden()
    else:
        ui("inspect-entry").click()
        if action == "rename":
            p.locator(".fv-name").last.click()
            v.set_object_metadata(h, name="Changed")
            p.locator(".fv-name").filter(has_text="Changed").wait_for()
        else:
            p.get_by_role("button", name="Collapse", exact=True).click()
            p.get_by_role("button", name="Expand", exact=True).wait_for()
    frames(p)
    p.keyboard.press(key)
    assert ui("inspect-finish").is_visible() == (key != "Escape")
    if key == "Space":
        expect(p.get_by_role("button", name="Collapse", exact=True)).to_be_focused()
    assert (state(p), state(q)) == original
    if key != "Escape":
        ui("inspect-finish").click()
    p.keyboard.press("k")
    expect_business(events, ("key_down", "k"))


@pytest.mark.parametrize("action", ["remove", "clear", "repeat", "pressed", "business"])
def test_redraw(scene, action):
    v, h, p, q, events = scene
    ui = p.get_by_test_id
    if action == "pressed":
        v.remove(h)
        h = v.add_points([POINT], size=16)
        wait_drawable(p, h)
        p.evaluate("""Object.defineProperty(navigator,'clipboard',{value:{
          writeText:() => new Promise(resolve => window.completeCopy = resolve)}})""")
    if action != "business":
        enter(p, h)
    if action == "pressed":
        if not ui("inspect-details").is_visible():
            ui("inspect-quick").click()
        expect(ui("point_index")).to_have_text("0")
        ui("inspect-copy").click()
        p.wait_for_function("!!window.completeCopy")
        p.mouse.move(*screen(p, POINT))
        p.mouse.down()
    for _ in range(2 if action == "repeat" else 1):
        if action == "remove":
            v.remove(h)
        else:
            v.clear()
        h = box(v)
        wait_drawable(p, h)
        wait_drawable(q, h)
        if action == "pressed":
            p.mouse.up()
            p.evaluate("window.completeCopy()")
            frames(p)
            assert not ui("inspect-sample").text_content()
            assert not p.locator(".fv-note").text_content()
        expect(ui("inspect-details")).to_be_hidden()
        assert not ui("handle").count()
        assert not p.locator(".fv-mark").is_visible()
        if action != "business":
            p.mouse.click(*screen(p, POINT))
            assert ui("inspect-finish").is_visible()
            expect(ui("handle")).to_have_text(h)
            assert not ui("point_index").count()
            assert not events
            assert not ui("inspect-history").is_visible()
            assert not q.get_by_test_id("inspect-finish").is_visible()
    if action != "business":
        p.keyboard.press("Escape")
    p.mouse.click(*screen(p, POINT))
    expect_business(events, ("picked", h))


def test_composition_tree_and_business_widget(scene):
    v, h, p, q, events = scene
    v.add_widget("text_input", "Operator", "")
    enter(p, h)
    ui = p.get_by_test_id
    ui("inspect-entry").click()
    search = ui("inspect-search")
    search.press_sequentially("Part")
    expect(search).to_be_focused()
    search.evaluate("""el=>el.dispatchEvent(new KeyboardEvent('keydown',
        {key:'Escape',isComposing:true,bubbles:true}))""")
    assert ui("inspect-finish").is_visible()
    search.fill("")
    p.locator(".fv-name").last.press("Enter")
    expect(ui("inspect-properties")).to_be_visible()
    control = p.get_by_role("textbox", name="Operator")
    control.press_sequentially("w test")
    control.press("Enter")
    expect(q.get_by_role("textbox", name="Operator")).to_have_value("w test")
    v.set_object_metadata(h, name="Rebuilt")
    p.locator(".fv-name").filter(has_text="Rebuilt").wait_for()
    assert ui("inspect-finish").is_visible()
    assert not events
    ui("inspect-entry").click()
    p.keyboard.press("Escape")
    assert not ui("inspect-finish").is_visible()


def test_two_vue_viewports_and_snapshot(tree_viz, browser):
    v, info = tree_viz
    second = v._client.send_command("create_view", {"scene_id": v.scene_id})["view_id"]
    box(v, parent=v.add_node(name="Cell"))
    repo = Path(__file__).resolve().parents[2]
    vite = repo / "examples/apps/simple_slider/node_modules/.bin/vite"
    port = free_port()
    server = subprocess.Popen([str(vite), str(Path(__file__).with_name("vue_inspection")),
                               "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
                              cwd=repo, stdout=subprocess.DEVNULL)
    p = browser.new_page()
    p.set_default_timeout(7000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    try:
        endpoint = f"http://127.0.0.1:{port}/"
        for _ in range(150):
            assert server.poll() is None
            try:
                with urlopen(endpoint, timeout=.2):
                    break
            except OSError:
                time.sleep(.02)
        # Save the actual Host snapshot to exercise replay without a preceding init.
        p.add_init_script("""window.sockets = {};
          window.WebSocket = class extends WebSocket {
            constructor(url, ...args) {
              super(url, ...args);
              sockets[new URL(url).searchParams.get('view_id')] = this;
              this.addEventListener('message', e => {
                if (typeof e.data === 'string' && JSON.parse(e.data).type === 'scene_snapshot')
                  this.snapshot = JSON.parse(e.data);
              });
            }
          }""")
        p.goto(f"{endpoint}?first={v.view_id}&second={second}&ws_port={info['port']}#token={info['token']}")
        p.wait_for_function("window.loaded === 2")
        left, right = p.locator(".frameviz-viewer").all()
        assert not left.get_by_test_id("inspect-entry").count()
        expect(left).to_have_attribute("data-fv-theme", "dark")
        expect(right).to_have_attribute("data-fv-theme", "light")
        if os.getenv('OUT'):
            p.screenshot(path=os.environ['OUT']+'/dual-vue.png')
        ui = right.get_by_test_id
        ui("inspect-entry").click()
        ui("inspect-pick").click()
        ui("inspect-entry").click()
        right.get_by_role("button", name="Collapse", exact=True).click()
        right.get_by_role("button", name="Expand", exact=True).wait_for()
        modes = "() => ['first','second'].map(k=>viewers[k].renderModeManager.getCurrentMode())"
        assert p.evaluate(modes) == ["solid", "solid"]
        left.locator("canvas").first.click()
        p.keyboard.press("w")
        p.wait_for_function("viewers.first.renderModeManager.getCurrentMode() !== 'solid'")
        assert p.evaluate(modes)[1] == "solid"
        assert ui("inspect-finish").is_visible()
        right.get_by_role("button", name="Expand", exact=True).press("Enter")
        right.get_by_role("button", name="Collapse", exact=True).wait_for()
        p.keyboard.press("w")
        assert p.evaluate(modes)[1] == "solid"
        replay = """([id,offset]) => {
          const s=sockets[id], revision=viewers.second.sceneRevision + offset;
          s.dispatchEvent(new MessageEvent('message', {
            data:JSON.stringify({...s.snapshot, revision})
          }));
        }"""
        p.evaluate(replay, [second, -1])
        frames(p)
        assert ui("inspect-finish").is_visible()
        p.evaluate(replay, [second, 0])
        expect(ui("inspect-finish")).to_be_hidden()
        assert not errors
    finally:
        p.close()
        server.terminate()
        server.wait(timeout=5)
