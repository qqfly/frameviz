"""Move a robot arm and see what its wrist camera sees in a second FrameViz window."""

import math
from contextlib import contextmanager

import frameviz as fv
from frameviz.host import find_host_executable
from frameviz.viz import _try_close_tauri_window, _try_open_tauri_window_with_retry


JOINTS = (
    ("Shoulder", (0, 0, 0.8), 24),
    ("Elbow", (0.72, 0, 0), 35),
    ("Wrist", (0.60, 0, 0), 90),
)
DESKTOP_REQUIRED = (
    "This example needs the FrameViz desktop App. Start a matching App or run "
    "python -m frameviz install-host in a desktop session."
)


@contextmanager
def native_view(title, width, x, **options):
    # Create the scene view first, then request a native window for that view.
    # window_mode=0 leaves presentation to this example.
    view = fv.open(title=title, width=width, height=480, window_mode=0, **options)
    try:
        if not _try_open_tauri_window_with_retry(
            view.view_id, title, width, 480, x, 76, None, scene_id=view.scene_id
        ):
            raise RuntimeError(DESKTOP_REQUIRED)
        if not view.wait_for_viewer(timeout=10):
            raise RuntimeError(f"FrameViz could not initialize the {title} window.")
        yield view
    finally:
        _try_close_tauri_window(view.view_id)
        view.close()


def build_arm(viz):
    """The scene tree propagates each joint's local rotation to the wrist."""
    viz.add_cylinder(radius=0.15, height=0.8, position=[0, 0, 0.4], color="#445063")
    joints = []
    for name, offset, _ in JOINTS:
        joint = viz.add_node(name=name, position=offset, parent=joints[-1] if joints else None)
        joints.append(joint)
    for joint, length, color in zip(joints, (0.72, 0.60), ("#e8923a", "#edb95b")):
        viz.add_box(size=[length, 0.15, 0.11], position=[length / 2, 0, 0],
                    color=color, parent=joint)
    viz.add_cylinder(radius=0.09, height=0.13, color="#5a6272", parent=joints[1])
    # Camera body and lens make the optical axis visible in the overview.
    viz.add_box(size=[0.19, 0.16, 0.12], position=[0, 0, -0.06],
                color="#303b50", parent=joints[-1], name="Camera body")
    viz.add_cylinder(radius=0.060, height=0.045, position=[0, 0, -0.139],
                     color="#49bed8", parent=joints[-1], name="Camera lens")
    return joints


def build_targets(viz):
    viz.add_box(size=[1.55, 1.65, 0.07], position=[1.02, 0, 0.035], color="#dce2e8",
                name="Work surface")
    for y, color in ((-0.49, "#4b83e2"), (0, "#e94f45"), (0.49, "#36a77d")):
        viz.add_box(size=[0.27, 0.22, 0.045], position=[1.23, y, 0.093], color=color)
        # An off-centre mark makes wrist rotation visible in the optical view.
        viz.add_box(size=[0.055, 0.055, 0.006], position=[1.30, y + 0.058, 0.118],
                    color="#ffffff")


def add_joint_controls(viz, joints):
    panel = viz.add_widget("group", "Joint angles")
    for joint, (name, offset, limit) in zip(joints, JOINTS):
        slider = viz.add_widget("number", f"{name} (°)", 0, minimum=-limit, maximum=limit,
                                step=1, update_mode="continuous", parent=panel)

        def rotate(event, joint=joint, offset=offset):
            half = math.radians(event["value"]) / 2
            viz.set_transform(joint, position=offset,
                              quaternion=[0, 0, math.sin(half), math.cos(half)])

        viz.on_widget_change(slider, rotate)


def main():
    if find_host_executable(native_only=True) is None:
        raise RuntimeError(DESKTOP_REQUIRED)
    with native_view("Robot overview", 620, 24) as overview:
        # Frame the arm to the left of the slider panel.
        overview.set_camera_view(eye=[3.07, -2.47, 2.47], target=[1.33, 0.38, 0.50], fov=42)
        overview.set_view_config(show_grid=False, show_axes=False, background="#f4f6fa")
        joints = build_arm(overview)
        build_targets(overview)

        # The camera sits just past the lens and points along local -Z.
        with native_view("Wrist camera", 500, 658, share_scene=overview.scene_id,
                         camera_view=dict(reference_frame=joints[-1], position=[0, 0, -0.165],
                                          quaternion=[0, 0, 0, 1], fov=64),
                         view_config=dict(show_grid=False, show_axes=False, show_widgets=False)):
            add_joint_controls(overview, joints)
            input("Move the joint sliders in Robot overview. Press Enter to close both windows. ")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        pass
    except RuntimeError as error:
        raise SystemExit(str(error)) from error
