"""Compare two cameras. Use --mounted to make the second camera follow the box."""

import argparse

import frameviz as fv


def build(independent=False, *, app=False, mounted=False):
    window_mode = 2 if app else 1
    left = fv.open(title="Front View", window_mode=window_mode, reuse_browser=False)
    try:
        title = "Mounted View" if mounted else "Top View"
        right = fv.open(title=title, window_mode=window_mode, reuse_browser=False,
                        share_scene=None if independent else left.scene_id)
    except BaseException:
        left.close()
        raise
    return left, right


def populate(left, right, independent=False, *, mounted=False):
    box = left.add_box(size=[0.8, 0.6, 0.6], position=[0, 0, 0.3], color="#4682b4")
    if independent:
        right.add_sphere(radius=0.3, position=[0, 0, 0.3], color="orange")
    left.set_camera_view(eye=[3, -4, 2], target=[0, 0, 0.3])
    if mounted:
        left.add_sphere(radius=0.2, position=[-0.7, 0.55, 0.2], color="orange")
        # The pose is in the box frame. The camera looks down its local -Z axis.
        right.set_camera_view(reference_frame=box, position=[0, 0, 3.7], quaternion=[0, 0, 0, 1])
    else:
        right.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0.3], up=[0, 1, 0])
    return box


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scene = parser.add_mutually_exclusive_group()
    scene.add_argument("--independent", action="store_true", help="Use separate scenes")
    scene.add_argument("--mounted", action="store_true", help="Attach the second camera to the box")
    parser.add_argument("--app", action="store_true", help="Prefer desktop App windows")
    args = parser.parse_args()
    left, right = build(args.independent, app=args.app, mounted=args.mounted)
    try:
        box = populate(left, right, args.independent, mounted=args.mounted)
        for view in (left, right):
            print(f"scene_id={view.scene_id} view_id={view.view_id}")
        if args.mounted:
            input("Drag to orbit in Front View. Mounted View follows the box. Enter to move the box. ")
        elif args.app:
            input("Rotate one window and compare the other. Enter to move the box. ")
        else:
            input("Rotate one View or refresh a tab. Enter to move the box. ")
        left.set_transform(box, position=[0.7, 0, 0.3])
        if args.mounted:
            input("In Mounted View the box stays centered and the orange sphere shifts. Enter to exit. ")
        else:
            input("Check which Views show the move. Enter to exit. ")
    finally:
        right.close()
        left.close()


if __name__ == "__main__":
    main()
