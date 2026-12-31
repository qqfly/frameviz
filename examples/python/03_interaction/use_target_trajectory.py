"""Drag a goal pose and redraw a trajectory computed by the application."""
import frameviz as fv
import numpy as np


def build(viz):
    target = viz.add_axes(length=.45, position=[1, 1, .5], name="Goal")
    viz.set_environment("technical")
    viz.set_view_config(show_axes=False)
    viz.set_camera_view(eye=[4, -5, 3], target=[0, 0, .5])
    viz.attach_gizmo(target, mask=7, size=.6)
    path = None

    def redraw(position):
        nonlocal path
        # Overlap small spheres to give the path real thickness in the scene.
        t = np.linspace(0, 1, 96)
        vertices = t[:, None] * np.asarray(position)
        vertices[:, 2] += .3 * np.sin(np.pi * t)
        if path is None:
            path = viz.add_instances("sphere", vertices, params={"radius": .04},
                                     color="#0f766e", name="Trajectory")
        else:
            viz.update_instances(path, positions=vertices)

    redraw([1, 1, .5])

    def transformed(event):
        if event.get("handle") == target:
            redraw(event["world_transform"]["position"])

    viz.on_transform(transformed)


if __name__ == "__main__":
    viz = fv.open(title="Interactive trajectory")
    build(viz)
    viz.keep_running()
