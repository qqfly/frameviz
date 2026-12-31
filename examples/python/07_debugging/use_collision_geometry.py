"""Do the same three balls still fit when only the handle proxy changes?"""
import argparse
from math import dist

import frameviz as fv


# name, centre, full size in metres. The same boxes drive drawing and testing.
BASKET = [
    ("floor", (0, 0, 0.04), (1.8, 1.0, 0.08)),
    ("left wall", (-0.86, 0, 0.22), (0.08, 1, 0.44)),
    ("right wall", (0.86, 0, 0.22), (0.08, 1, 0.44)),
    ("front wall", (0, -0.46, 0.22), (1.64, 0.08, 0.44)),
    ("back wall", (0, 0.46, 0.22), (1.64, 0.08, 0.44)),
    ("front post", (0, -0.46, 0.65), (0.09, 0.08, 0.42)),
    ("back post", (0, 0.46, 0.65), (0.09, 0.08, 0.42)),
    ("handle", (0, 0, 0.90), (0.09, 1, 0.08)),
]
PLUG = ("filled opening", (0, 0, 0.47), (0.14, 0.84, 0.78))
RADIUS = 0.10
# Original IDs deliberately differ from the indices in this filtered point cloud.
SAMPLES = [("103", (-0.43, 0, 0.24)), ("18", (0, 0, 0.24)), ("72", (0.78, 0, 0.24))]


def reason(point, filled):
    for name, center, size in BASKET + ([PLUG] if filled else []):
        # Closest point on the box. Touching also counts as a collision.
        nearest = [max(c-s/2, min(p, c+s/2)) for p, c, s in zip(point, center, size)]
        if dist(point, nearest) <= RADIUS:
            return name
    return "clear"


def build(viz):
    viz.set_environment("minimal")
    viz.set_view_config(show_axes=False)
    viz.set_camera_view(eye=[1.65, -3.3, 2.1], target=[0.05, 0, 0.43])
    shell = viz.add_node(name="Basket")
    for name, center, size in BASKET:
        viz.add_box(size, position=center, color=[0.25, 0.50, 0.68, 0.55],
                    name=name, parent=shell)
    name, center, size = PLUG
    plug = viz.add_box(size, position=center, color=[1, 0.45, 0.06, 0.55],
                       name=name, parent=shell)
    ball = viz.add_sphere(RADIUS, name="Selected ball", parent=shell)
    ids = [key for key, _ in SAMPLES]
    cloud = viz.add_points([p for _, p in SAMPLES], size=14, color="#172554", name="Samples")
    coarse = viz.add_widget("checkbox", "Fill opening", True)
    selection = viz.add_widget("select", "Sample ID", ids[1], choices=ids)
    inspect = viz.add_widget("checkbox", "Pick points only", False)
    report = viz.add_widget("text", "Collision test", "")

    def redraw(_=None):
        filled = viz.get_widget_value(coarse)
        index = ids.index(viz.get_widget_value(selection))
        results = [reason(p, filled) for _, p in SAMPLES]
        viz.set_visible(plug, filled)
        viz.set_transform(ball, position=SAMPLES[index][1])
        viz.set_color(ball, "#059669" if results[index] == "clear" else "#dc2626")
        viz.set_widget_value(report, " / ".join(f"{key} {r}" for key, r in zip(ids, results)))

    def pick(event):
        if event.get("handle") == cloud:
            viz.set_widget_value(selection, ids[event["point_index"]])
            viz.set_widget_value(inspect, False)
            redraw()
            viz.set_visible(shell, True)
            viz.set_pick_config(enabled=False)

    # A visible transparent wall can still intercept clicks. Hide the group
    # temporarily, leaving only the original candidate positions selectable.
    def pick_mode(enabled):
        viz.set_visible(shell, not enabled)
        viz.set_pick_config(enabled=enabled, mode="point", button=0, ctrl_modifier=False,
                            point_threshold=0.045)

    viz.on_widget_change(inspect, lambda event: pick_mode(event["value"]))
    viz.on_widget_change(selection, redraw)
    viz.on_widget_change(coarse, redraw)
    viz.on_pick(pick)
    redraw()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-window", action="store_true", help="Attach a Viewer separately")
    args = parser.parse_args()
    viz = fv.open(title="Collision geometry", width=1100, height=720,
                  window_mode=0 if args.no_window else None)
    try:
        build(viz)
    except BaseException:
        viz.close()
        raise
    print(f"View {viz.view_id} | Ctrl+C to exit", flush=True)
    viz.keep_running()
