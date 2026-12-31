"""Which arm received a tabletop in the wrong frame? All lengths are metres."""
import argparse
from math import cos, sin, radians

import frameviz as fv


# Pose = (x, y, z, yaw). Only rotation about Z is needed in this example.
BASES = {"Left": (-0.80, -0.45, 0, radians(25)),
         "Right": (0.80, -0.45, 0, radians(-35))}
TABLE = (0, 0.20, 0.46, radians(10))
PROBE = (-0.28, 0.18, 0.46, 0)
SIZE = (1.12, 0.62, 0.08)


def relative(frame, obj):
    """Subtract the frame origin, then rotate by the inverse yaw."""
    x, y, z, yaw = frame
    dx, dy = obj[0] - x, obj[1] - y
    return (cos(yaw)*dx + sin(yaw)*dy, -sin(yaw)*dx + cos(yaw)*dy,
            obj[2] - z, obj[3] - yaw)


def pose(p):
    return [*p[:3], 0, 0, sin(p[3]/2), cos(p[3]/2)]  # xyzw


def check_probe(base, table_input):
    """Would this arm's obstacle test detect the known point inside the table?"""
    local = relative(table_input, relative(base, PROBE))
    return all(abs(v) <= length/2 for v, length in zip(local[:3], SIZE))


def build(viz):
    # One producer forgot the world-to-base conversion. Keep these inputs unchanged
    # so that switching hypotheses never applies a correction twice.
    received = {"Left": relative(BASES["Left"], TABLE), "Right": TABLE}
    viz.set_environment("minimal")
    viz.set_view_config(show_axes=False)
    viz.set_camera_view(eye=[1.1, -3.6, 3.0], target=[0.23, 0, 0.32])
    viz.add_box(SIZE, pose=pose(TABLE), color="#94a3b8", name="World table",
                tags={"case": "coordinate_mismatch", "source": "world"})
    viz.add_sphere(0.035, position=PROBE[:3], color="#dc2626", name="Probe")
    # Put a visible pointer above the buried probe.
    viz.add_arrow(start=[*PROBE[:2], 0.78], end=[*PROBE[:2], 0.51],
                  radius=0.012, color="#dc2626")

    tables = {}
    for side, base in BASES.items():
        color = "#2563eb" if side == "Left" else "#ea580c"
        frame = viz.add_node(name=side + " base", pose=pose(base))
        viz.add_axes(length=0.29, radius=0.009, parent=frame)
        viz.add_box([0.20, 0.20, 0.10], position=[0, 0, 0.05], parent=frame, color=color)
        # The two simplified arms identify the coordinate frames only.
        reach = 0.38 if side == "Left" else -0.38
        viz.add_box([0.09, 0.09, 0.54], position=[0, 0, 0.37], parent=frame, color=color)
        viz.add_sphere(0.078, position=[0, 0, 0.64], parent=frame, color="#334155")
        viz.add_box([abs(reach), 0.08, 0.08], position=[reach/2, 0, 0.64],
                    parent=frame, color=color)
        viz.add_sphere(0.055, position=[reach, 0, 0.64], parent=frame, color="#334155")
        viz.add_text_3d(side, [0, 0, 0.85], parent=frame, background_color=color)
        # Keep the exact input pose on the node. Draw its outline just above
        # the surface, with different line heights for coincident tables.
        tables[side] = viz.add_node(parent=frame, name=side + " input",
                                    tags={"case": "coordinate_mismatch", "source": side})
        x, y = SIZE[0]/2, SIZE[1]/2
        z = SIZE[2]/2 + (0.01 if side == "Left" else 0.03)
        for a, b in [(x, 0), (-x, 0), (0, y), (0, -y)]:
            size = [0.016, 2*y, 0.016] if a else [2*x, 0.016, 0.016]
            viz.add_box(size, position=[a, b, z], color=color, parent=tables[side])

    choice = viz.add_widget("select", "Convert from world", "Neither",
                            choices=["Neither", "Left", "Right"])
    result = viz.add_widget("text", "Probe inside table", "")

    def evaluate(side_to_convert):
        updates, answers = [], []
        for side, base in BASES.items():
            sample = received[side]
            if side == side_to_convert:
                sample = relative(base, sample)
            hit = check_probe(base, sample)
            answers.append(side + (" HIT" if hit else " MISS"))
            updates.append({"handle": tables[side], "pose": pose(sample)})
        viz.set_object_transforms(updates)
        viz.set_widget_value(result, " / ".join(answers))

    evaluate("Neither")
    viz.on_widget_change(choice, lambda event: evaluate(event["value"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-window", action="store_true", help="Attach a Viewer separately")
    args = parser.parse_args()
    viz = fv.open(title="Which frame?", width=1100, height=720,
                  window_mode=0 if args.no_window else None)
    try:
        build(viz)
    except BaseException:
        viz.close()
        raise
    print(f"View {viz.view_id} | Ctrl+C to exit", flush=True)
    viz.keep_running()
