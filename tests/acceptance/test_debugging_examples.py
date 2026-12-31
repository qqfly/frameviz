"""Regression checks for the three synthetic debugging lessons."""
from pathlib import Path
import runpy
import time

import pytest

from test_python_scene_tree import standalone, tree_viz

LESSONS = Path(__file__).resolve().parents[2] / "examples/python/07_debugging"


def lesson(name):
    return runpy.run_path(str(LESSONS / (name + ".py")))


def change(viz, label, value, expected):
    widget = next(w for w in viz.get_display_state()["widgets"] if w["label"] == label)
    viz.set_widget_value(widget["id"], value, emit=True)
    deadline = time.monotonic() + 3
    while True:
        state = viz.get_display_state()
        text = next(w["value"] for w in state["widgets"] if w["kind"] == "text")
        if expected in text:
            return state
        if time.monotonic() >= deadline:
            pytest.fail(f"{label}={value} expected {expected!r}, got {text!r}")
        time.sleep(0.02)


def test_world_to_base_hypotheses(tree_viz):
    viz, _ = tree_viz
    measure = lesson("inspect_coordinates")["measure"]
    with pytest.raises(ValueError, match="View ID"):
        list(measure(viz.get_display_state()))
    lesson("use_coordinate_mismatch")["build"](viz)
    before = viz.get_display_state()
    left, right = list(measure(before))
    assert left[1:] == pytest.approx((0, 0), abs=1e-5)
    assert right[1:] == pytest.approx((1035.89, 35), abs=0.01)
    wrong = change(viz, "Convert from world", "Left", "Left MISS / Right MISS")
    assert list(measure(wrong))[0][1:] == pytest.approx((1001.05, 25), abs=0.01)
    fixed = change(viz, "Convert from world", "Right", "Left HIT / Right HIT")
    for _, mm, angle in measure(fixed):
        assert (mm, angle) == pytest.approx((0, 0), abs=1e-5)
    reset = change(viz, "Convert from world", "Neither", "Left HIT / Right MISS")
    assert list(measure(reset)) == [left, right]


def test_collision_controls_preserve_real_contacts(tree_viz):
    viz, _ = tree_viz
    lesson("use_collision_geometry")["build"](viz)
    open_state = change(viz, "Fill opening", False, "103 clear / 18 clear / 72 right wall")
    closed = change(viz, "Fill opening", True, "103 clear / 18 filled opening / 72 right wall")
    for state, visible in [(open_state, False), (closed, True)]:
        proxy = next(o for o in state["objects"] if o["name"] == "filled opening")
        assert proxy["effective_visible"] is visible


def test_trajectory_samples_and_zero_error(tree_viz):
    viz, _ = tree_viz
    lesson("use_trajectory_error")["build"](viz)
    for sample, text in [(0, "#0   dz +0.0"), (20, "#20   dz +50.6"),
                         (20.5, "#21   dz +57.5"), (40, "#40   dz +160.0"), (80, "#80   dz +0.0")]:
        state = change(viz, "Sample", sample, text)
        objects = {o["name"]: o for o in state["objects"]}
        z = [objects[name + " sample"]["world_transform"]["position"][2] for name in ("Planned", "Measured")]
        bar = objects["Height error"]
        assert bar["visible"] == (sample not in (0, 80))
        if bar["visible"]:
            assert bar["geometry_scale"][2] == pytest.approx(z[1]-z[0])
            assert bar["world_transform"]["position"][2] == pytest.approx(sum(z)/2)
