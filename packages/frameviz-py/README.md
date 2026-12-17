# FrameViz

FrameViz is a lightweight 3D visualization and debugging tool for Python and C++.

**Multiple programs can inspect and update the same 3D scene.** Keep a Python or C++ program running and connect from another terminal to check coordinates, move objects or add annotations.

A coding agent can use the same Python API to compare the scene with your code and help you verify a fix.

[Interactive tutorials](https://frameviz.qqfly.net/docs/) · [Python and C++ examples](https://github.com/qqfly/frameviz/tree/main/examples) · [Upgrading from 0.5](https://github.com/qqfly/frameviz/blob/main/docs/COMPATIBILITY.md#upgrading-to-06)

## Try a debugging example

Select an image or title to try the demo in your browser. No installation required.

| [Why does one arm miss the table?](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [Why is the gap blocked?](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [Where is the largest tracking error?](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| --- | --- | --- |
| [![Table outlines in two coordinate frames](https://frameviz.qqfly.net/results/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [![A test sphere under a basket handle](https://frameviz.qqfly.net/results/debug-collision_geometry.png)](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [![Planned and measured paths](https://frameviz.qqfly.net/results/debug-trajectory_error.png)](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| [Python source](https://github.com/qqfly/frameviz/blob/main/examples/python/07_debugging/use_coordinate_mismatch.py) | [Python source](https://github.com/qqfly/frameviz/blob/main/examples/python/07_debugging/use_collision_geometry.py) | [Python source](https://github.com/qqfly/frameviz/blob/main/examples/python/07_debugging/use_trajectory_error.py) |

## Install

Use Python 3.9 or newer on Apple Silicon macOS or x86-64 Ubuntu 22.04 or 24.04.

```sh
python -m pip install frameviz
```

The wheel includes the Python SDK, a local Host and a browser Viewer. `fv.open()` uses a matching desktop App if installed. Otherwise it opens the browser, or prints a private Viewer URL on a headless machine. The bundled Host works offline.

- **Optional desktop window.** Run `python -m frameviz install-host` once to download and verify the matching App. See [offline installation](https://github.com/qqfly/frameviz/blob/main/docs/INSTALLATION.md#optional-desktop-app).
- **C++ users.** Download the separate [C++ SDK](https://github.com/qqfly/frameviz/releases). It can use the same Host as Python.
- **Upgrading from 0.5.** Upgrade the Host, Viewer and SDKs together and rebuild C++ clients. Version 0.6 cannot connect to a 0.5 runtime.

Native Ubuntu GPU and physical-pointer validation is pending.

## Start in Python or IPython

![A Python terminal opens a FrameViz view, draws axes, points, and a box, then changes the box color and position.](https://raw.githubusercontent.com/qqfly/frameviz/main/docs/media/python-terminal-and-view.webp)

```python
import frameviz as fv

viz = fv.open()
frame = viz.add_axes(length=0.8)
pts = [(i/10, i%4/5, .4) for i in range(14)]
cloud = viz.add_points(pts, color="#2563eb", size=10)
box = viz.add_box(position=[1.7, 0, 0.5])
viz.set_color(box, "#f59e0b")
viz.set_transform(box, position=[1.7, 0.7, 0.5])
```

In IPython you can keep adding or moving objects. In a standalone script, add `viz.keep_running()` at the end and press Ctrl+C to finish.

## Inspect a running scene

Keep the first session open and run `print(viz.view_id)`. In a second Python terminal on the same Host, enter that ID when prompted. You can also use the View ID from a C++ program.

```python
import frameviz as fv

source = fv.connect(view_id=input("View ID: ").strip())
print(source.describe_scene(include_bounds=True))
```

This prints object names, poses and available bounds. For a missing STL or DAE, use `source.get_model_status([handle])` on the original View. A new View loads the model again.

To look from another angle, open a second View on this connection's Host.

```python
side = fv.open(share_scene=source, title="Inspection")
side.set_camera_view(eye=[0, 0, 6], target=[0, 0, 0], up=[0, 1, 0])
```

Each camera moves independently. Editing a 3D object changes it in both views. When finished, call `side.close()` and `source.close()`. The original program keeps its window.

### Working with a coding agent

In a [recorded UR5e simulation](https://github.com/qqfly/frameviz#working-with-a-coding-agent), MuJoCo reported 2.5 mm of overlap. The developer asked Codex to point out the contact. Codex checked the displayed pose, moved the camera and drew an arrow in the same FrameViz window. It then removed only the arrow so the developer could check the next pose from the same angle.

For a read-only first step, ask the agent to check the box from the example above.

> Does the box rest on the ground? Check its world position and bounds. Leave the camera, objects and files unchanged.

Give the agent the View ID, Scene ID and box handle from `print(viz.view_id, viz.scene_id, box)`. Keep the authenticated Viewer URL private. `fv.connect()` allows writes, so agree on any edits or camera changes first.

## Run the examples locally

Download the matching [Python and C++ examples](https://github.com/qqfly/frameviz/blob/main/examples/INVENTORY.md) into a new directory and run the two-arm example.

```sh
python -m frameviz download-examples --output ./frameviz-examples
python frameviz-examples/examples/python/07_debugging/use_coordinate_mismatch.py
```

[Use a second terminal](https://github.com/qqfly/frameviz/blob/main/examples/python/07_debugging/README.md) to compare the table poses before and after changing the coordinate transform.

## Work with your own geometry

![FrameViz drawables and their Python and C++ APIs](https://raw.githubusercontent.com/qqfly/frameviz/138945679667a8361a3dcac35152da68482049e7/docs/media/drawables-overview.png)

- **Inspect your data in context.** Draw points, lines, meshes, coordinate frames, and labels together. Attach geometry to a sensor or robot link so it follows the parent pose. Open a second view for an independent camera. [Scene tree](https://github.com/qqfly/frameviz/blob/main/examples/python/05_scene/use_scene_tree.py) · [Multiple views](https://github.com/qqfly/frameviz/blob/main/examples/python/02_camera_views/use_multi_view.py)
- **Refresh a point cloud in place.** Call `batch = viz.update_points(cloud, next_positions)` with the next N×3 array. A pick carries `data_seq` and `point_index` so you can look up the point in the right batch.
- **Make the viewer an input to your program.** Click a point to look up its input array index. Drag a goal pose to recompute and redraw a path with your own code. Add sliders for interactive tuning. [Point picking](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_picking.py) · [Interactive trajectory](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_target_trajectory.py) · [Widgets](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_widget_panel.py)

The [SO-101 example](https://github.com/qqfly/frameviz/blob/main/examples/python/04_robotics/extra/README.md) combines mesh geometry, parent-relative poses, and joint sliders in one scene. The [robot wrist camera example](https://github.com/qqfly/frameviz/blob/main/examples/python/04_robotics/use_robot_wrist_camera.py) pairs the arm overview with a tool-mounted camera in two native windows.

## Embed the viewer in a Vue app

![A Vue slider sends a move through a C++ backend. Python attaches to the same view and moves the same box.](https://raw.githubusercontent.com/qqfly/frameviz/main/docs/media/vue-cpp-python-attach.webp)

The Vue slider moves a box in a scene created by C++. Python then attaches to the running view with `fv.connect()` and moves the same box again. The embedded viewport shows both updates. [Vue and C++ example](https://github.com/qqfly/frameviz/blob/main/examples/apps/simple_slider/README.md)

## Share a PNG or interactive HTML

Create a PNG from a temporary camera, even with no viewer window open. For a tutorial, export a standalone HTML scene with an optional precomputed pose animation. Readers can orbit the scene, play or seek the animation, and open the page offline in their browser. Both require `python -m pip install 'frameviz[capture]'` and `python -m playwright install chromium`. [PNG example](https://github.com/qqfly/frameviz/blob/main/examples/python/06_scene_output/save_png.py) · [Offline HTML example](https://github.com/qqfly/frameviz/blob/main/examples/python/06_scene_output/export_html.py)

[Python API reference](https://github.com/qqfly/frameviz/blob/main/docs/API_Definition.md) · [Distribution guide](https://github.com/qqfly/frameviz/blob/main/docs/PYTHON_DISTRIBUTION.md)
