"""A late or reloaded Viewer must pick the same objects as a live one."""
import math

import frameviz as fv
import numpy as np
import pytest

from test_browser_reuse import browser_runtime
from test_scene_tree_browser import screen, wait_drawable
from test_standalone_viewer import standalone


def test_pick_config_before_open_reload_and_view_isolation(browser_runtime):
    context, _, errors = browser_runtime
    first = fv.open(window_mode=0)
    second = fv.open(window_mode=0, share_scene=first.scene_id)
    try:
        handle = first.add_box()
        first.set_pick_config(enabled=True, mode="point", point_threshold=0.04, button=0)
        first.set_pick_config(marker_size=0.2)
        page = context.new_page()
        page.goto(first.get_viewer_url())
        wait_drawable(page, handle)
        config = first.get_pick_config()
        assert config["enabled"] and config["mode"] == "point"
        assert config["button"] == 0 and config["point_threshold"] == 0.04
        assert config["marker_size"] == 0.2
        first.set_pick_config(ctrl_modifier=True)
        page.reload()
        wait_drawable(page, handle)
        assert first.get_pick_config() == dict(config, ctrl_modifier=True)
        other = context.new_page()
        other.goto(second.get_viewer_url())
        wait_drawable(other, handle)
        assert not second.get_pick_config()["enabled"]
        with pytest.raises(RuntimeError, match="ERR_INVALID_ARGS"):
            first._client.send_command("set_pick_config", {
                "view_id": first.view_id, "enabled": False, "button": 9})
        page.reload()
        wait_drawable(page, handle)
        assert first.get_pick_config() == dict(config, ctrl_modifier=True)
        assert not errors
    finally:
        second.close()
        first.close()


def test_instanced_pick_and_world_normal(browser_runtime):
    _, pages, errors = browser_runtime
    viz = fv.open(window_mode=1)
    try:
        page = pages[-1]
        angle = math.pi / 6
        q = [0, math.sin(angle/2), 0, math.cos(angle/2)]
        positions = np.array([[-0.55, 0, 0], [0.55, 0, 0]])
        boxes = viz.add_instances("box", positions, quats=np.array([[0, 0, 0, 1], q]),
                                  params={"size": [0.6, 0.6, 0.12]})
        viz.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0], up=[0, 1, 0])
        viz.set_pick_config(enabled=True, button=0)
        wait_drawable(page, boxes)
        for i in (1, 0):
            page.mouse.click(*screen(page, positions[i].tolist()))
            event = viz._client.wait_for_event("picked", timeout=3)
            assert event and event["handle"] == boxes
            assert event.get("instance_index") == i and event["point_index"] is None
            info = viz.get_picked_info()
            assert info["instance_index"] == i
            expected = [math.sin(angle*i), 0, math.cos(angle*i)]
            assert info["normal_world"] == pytest.approx(expected, abs=1e-5)
        page.mouse.click(*screen(page, [0, 0, 0]))
        assert viz._client.wait_for_event("picked", timeout=3)["hit_type"] == "none"
        assert viz.get_picked_info()["instance_index"] is None
        assert not errors
    finally:
        viz.close()


def test_basket_pick_after_refresh_maps_to_original_ids(browser_runtime):
    from playwright.sync_api import expect
    from test_debugging_examples import lesson

    _, pages, errors = browser_runtime
    viz = fv.open(window_mode=1, width=1100, height=720)
    try:
        page = pages[-1]
        demo = lesson("use_collision_geometry")
        demo["build"](viz)
        cloud = next(o["handle"] for o in viz.list_objects() if o["name"] == "Samples")
        checkbox = page.locator('input[type="checkbox"]:visible').last
        selector = page.locator("select:visible").last
        for index, (key, position) in enumerate(demo["SAMPLES"]):
            checkbox.check()
            page.wait_for_function("() => window.__FRAMEVIZ_CORE__.pickingManager.getConfig().enabled")
            if index == 1:
                page.reload()
                wait_drawable(page, cloud)
                expect(checkbox).to_be_checked()
                assert viz.get_pick_config()["enabled"]
            page.mouse.click(*screen(page, list(position)))
            expect(selector).to_have_value(key)
            expect(checkbox).not_to_be_checked()
            page.wait_for_function("() => !window.__FRAMEVIZ_CORE__.pickingManager.getConfig().enabled")
        assert not errors
    finally:
        viz.close()
