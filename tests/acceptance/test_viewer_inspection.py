"""Run against a freshly embedded Viewer, using the existing private Host fixture."""
from playwright.sync_api import expect

from test_python_scene_tree import standalone, tree_viz
from test_scene_tree_browser import screen, wait_drawable
from test_widget_browser import widget_pages


def test_failed_hidden_child_is_a_single_read_only_result(widget_pages):
    viz, _, (page, other) = widget_pages
    parent = viz.add_node(name="Cell")
    viz.set_visible(parent, False)
    model = viz.load_mesh(url="/missing.stl", parent=parent)
    first = viz.get_display_state()
    page.get_by_role("button", name="Scene tree").click()
    failed = page.get_by_test_id("inspect-failed")
    expect(failed).to_have_text("Failed to load (1)")
    failed.click()
    expect(page.get_by_test_id('inspect-details')).to_be_hidden()
    page.get_by_test_id('inspect-properties').click()
    card = page.get_by_test_id("inspect-details")
    expect(card.get_by_test_id("handle")).to_have_text(model)
    expect(card.get_by_test_id("inspect-ancestor")).to_have_text(parent)
    expect(card.get_by_test_id("visibility")).to_have_text("Hidden")
    expect(card.get_by_test_id("load")).to_have_text("Failed to load")
    expect(card).to_contain_text("Load status (this page)")
    expect(card.get_by_test_id("ancestor")).to_have_text("Hidden by Cell")
    expect(card.get_by_test_id("inspect-focus")).to_be_disabled()
    expect(other.get_by_test_id("inspect-details")).to_be_hidden()
    assert first == viz.get_display_state()


def test_point_reading_expires_without_retargeting_business_selection(widget_pages):
    viz, _, (page, _) = widget_pages
    viz.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
    viz.set_pick_config(enabled=True, button=0, mode="point", ctrl_modifier=False)
    cloud = viz.add_points([[.3, 0, 0], [0, 0, 0]], size=14)
    wait_drawable(page, cloud)
    before = viz.get_picked_info()
    page.get_by_role("button", name="Scene tree").click()
    page.get_by_role("button", name="Pick in scene").click()
    for i, x in [(0, .3), (1, 0)]:
        page.mouse.click(*screen(page, [x, 0, 0]))
        if i == 0:
            expect(page.get_by_test_id("inspect-details")).to_be_hidden()
            page.get_by_test_id("inspect-quick").click()
        expect(page.get_by_test_id("point_index")).to_have_text(str(i))
    assert before == viz.get_picked_info()
    reading = page.get_by_test_id("inspect-sample")
    old = reading.inner_text()
    viz.update_points(cloud, [[0, 0, 0], [.3, 0, 0]])
    expect(page.get_by_test_id("inspect-expired")).to_be_visible()
    expect(page.get_by_test_id("inspect-copy")).to_be_disabled()
    expect(page.get_by_test_id("inspect-focus")).to_be_disabled()
    assert old == reading.inner_text()
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("inspect-details")).to_be_visible()
    page.get_by_test_id("inspect-close").click()
    expect(page.get_by_test_id("inspect-details")).to_be_hidden()
    page.mouse.click(*screen(page, [0, 0, 0]))
    event = viz._client.wait_for_event("picked", timeout=3)
    assert event and event["handle"] == cloud and event["point_index"] == 0


def test_copied_point_tracks_batch_and_view_binding(widget_pages):
    viz, _, (page, _) = widget_pages
    viz.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
    point = [.3, 0, 0]
    cloud = viz.add_points([point], size=14)
    ui = page.get_by_test_id
    # Exercise the Viewer copy button without writing to the system clipboard.
    page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async text => { window.copiedReference = text }}
    })""")

    def pick_and_copy():
        wait_drawable(page, cloud)
        if not ui("inspect-finish").is_visible():
            if not ui("inspect-pick").is_visible():
                ui("inspect-entry").click()
            ui("inspect-pick").click()
        page.mouse.click(*screen(page, point))
        if not ui("inspect-details").is_visible():
            ui("inspect-quick").click()
        expect(ui("point_index")).to_have_text("0")
        page.evaluate("window.copiedReference = null")
        ui("inspect-copy").click()
        page.wait_for_function("!!window.copiedReference")
        ref = dict(pair.split("=", 1) for pair in page.evaluate("window.copiedReference").split())
        state = viz.get_display_state()
        obj, = [o for o in state["objects"] if o["handle"] == cloud]
        assert state["binding_epoch"] and ref == {
            "view": state["view_id"], "scene": state["scene_id"], "binding": state["binding_epoch"],
            "handle": cloud, "type": "points", "point_index": "0", "data_seq": str(obj["data_seq"]),
        }
        return ref

    first = pick_and_copy()
    viz.update_points(cloud, [point, [0, 0, 0]])
    expect(ui("inspect-expired")).to_be_visible()
    expect(ui("inspect-copy")).to_be_disabled()
    updated = pick_and_copy()
    assert first["binding"] == updated["binding"] and first["data_seq"] != updated["data_seq"]

    viz.attach_scene(viz.scene_id)
    expect(ui("inspect-details")).to_be_hidden()
    rebound = pick_and_copy()
    assert rebound["binding"] != updated["binding"]
    assert rebound == dict(updated, binding=rebound["binding"])
