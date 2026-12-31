"""Browser focus transitions and loss of the inspected presentation."""
from playwright.sync_api import expect

from test_inspection_ownership import POINT, box, browser, enter, expect_business, scene, state
from test_lan_viewer import lan_host
from test_python_scene_tree import standalone, tree_viz
from test_scene_tree_browser import frames, screen, wait_drawable


def check_shortcuts(p, q, events, original):
    for key in ("w", "Space", "Control+3"):
        p.keyboard.press(key)
        assert p.get_by_test_id("inspect-finish").is_visible()
        assert (state(p), state(q)) == original
        assert not events


def test_clear_twice_before_release(scene):
    v, h, p, q, events = scene
    enter(p, h)
    ui = p.get_by_test_id
    p.mouse.move(*screen(p, POINT))
    p.mouse.down()
    for _ in range(2):
        v.clear()
        new = box(v)
        wait_drawable(p, new)
        wait_drawable(q, new)
        assert ui("inspect-finish").is_visible()
        assert not ui("inspect-details").is_visible()
    p.mouse.up()
    frames(p)
    assert not ui("handle").count() and not events
    p.mouse.click(*screen(p, POINT))
    expect(ui("handle")).to_have_text(new)
    assert not q.get_by_test_id("inspect-finish").is_visible()
    assert not events
    ui("inspect-finish").click()
    p.mouse.click(*screen(p, POINT))
    expect_business(events, ("picked", new))


def test_clear_during_search_then_shortcuts(scene):
    v, h, p, q, events = scene
    enter(p, h)
    original = state(p), state(q)
    ui = p.get_by_test_id
    ui("inspect-entry").click()
    ui("inspect-search").fill("Part")
    expect(ui("inspect-search")).to_be_focused()
    v.clear()
    new = box(v)
    wait_drawable(p, new)
    wait_drawable(q, new)
    check_shortcuts(p, q, events, original)
    p.mouse.click(*screen(p, POINT))
    expect(ui("handle")).to_have_text(new)
    p.keyboard.press("Escape")
    assert not ui("inspect-finish").is_visible()
    p.keyboard.press("k")
    expect_business(events, ("key_down", "k"))


def test_disabled_copy_then_held_escape(scene):
    v, h, p, q, events = scene
    v.remove(h)
    cloud = v.add_points([POINT], size=16)
    wait_drawable(p, cloud)
    wait_drawable(q, cloud)
    enter(p, cloud)
    original = state(p), state(q)
    ui = p.get_by_test_id
    ui("inspect-copy").focus()
    expect(ui("inspect-copy")).to_be_focused()
    v.update_points(cloud, [[0, 0, 0]])
    expect(ui("inspect-copy")).to_be_disabled()
    expect(ui("inspect-expired")).to_be_visible()
    frames(p)
    assert p.evaluate("document.activeElement === document.body")
    check_shortcuts(p, q, events, original)
    p.keyboard.down("Escape")
    p.keyboard.down("Escape")
    p.keyboard.up("Escape")
    assert not ui("inspect-finish").is_visible()
    p.keyboard.press("k")
    expect_business(events, ("key_down", "k"))


def test_unrelated_input_keeps_focus_during_clear(scene):
    v, h, p, q, events = scene
    v.add_widget("text_input", "Note", "")
    enter(p, h)
    note = p.get_by_role("textbox", name="Note")
    note.click()
    v.set_object_metadata(h, name="Rebuilt")
    expect(p.get_by_test_id("inspect-details")).to_contain_text("Rebuilt")
    expect(note).to_be_focused()
    note.press("Escape")
    note.press_sequentially("w part")
    note.press("Enter")
    expect(q.get_by_role("textbox", name="Note")).to_have_value("w part")
    assert p.get_by_test_id("inspect-finish").is_visible()
    assert not events
    # An independent host-page control survives replacement of the scene widgets.
    p.evaluate("""() => {
      const input = document.createElement('input');
      input.id = 'outside'; document.body.append(input); input.focus();
    }""")
    v.clear()
    wait_drawable(p, box(v))
    expect(p.locator("#outside")).to_be_focused()
    p.keyboard.type("w test")
    expect(p.locator("#outside")).to_have_value("w test")
    assert p.get_by_test_id("inspect-finish").is_visible()
    assert not events


def test_guest_rebind_revokes_input(tmp_path, browser):
    with lan_host(tmp_path) as (v, _, _):
        v.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
        h = box(v)
        p = browser.new_page(viewport={"width": 1100, "height": 720})
        try:
            p.goto(v.get_lan_view_link())
            wait_drawable(p, h)
            enter(p, h)
            p.mouse.down()
            other = v._client.send_command("create_view", {})
            v._client.send_command("attach_scene", {"view_id": v.view_id, "scene_id": other["scene_id"]})
            expect(p.get_by_test_id("inspect-entry")).to_be_hidden()
            p.mouse.up()
            assert not p.get_by_test_id("inspect-finish").is_visible()
            assert not p.get_by_test_id("handle").count()
            assert not p.locator(".fv-mark").is_visible()
        finally:
            p.close()
