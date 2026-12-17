# FrameViz

**Draw and debug 3D data from Python or C++.** Pick a point to find its array index. Drag a target to rerun your own calculation. Connect from another Python terminal to inspect a running scene without moving the user's camera.

[Interactive tutorials](https://frameviz.qqfly.net/docs/) · [Examples](https://github.com/qqfly/frameviz/tree/main/examples) · [Upgrading from 0.5](https://github.com/qqfly/frameviz/blob/main/docs/COMPATIBILITY.md#upgrading-to-06)

![A Python terminal opens a FrameViz view, draws axes, points, and a box, then changes the box color and position.](https://raw.githubusercontent.com/qqfly/frameviz/main/docs/media/python-terminal-and-view.webp)

Watch a live Python session build the scene one command at a time. The commands are in the quick start below.

## Install

FrameViz requires Python 3.9 or newer. On Apple Silicon macOS and x86-64 Ubuntu 22.04 or 24.04, the 0.6.0 wheel includes the local Host and browser Viewer.

```sh
python -m pip install frameviz
```

`fv.open()` uses a matching FrameViz App when available and otherwise opens the browser. On a headless machine it prints a private Viewer URL. The bundled Host starts offline.

For a standalone desktop window, run `python -m frameviz install-host` once with a desktop session, or call `frameviz.install_host()` from a notebook in that session. The installer verifies the matching runtime archive. See the [installation guide](https://github.com/qqfly/frameviz/blob/main/docs/INSTALLATION.md) for offline setup and [GitHub Releases](https://github.com/qqfly/frameviz/releases) for C++ SDK archives.

Native Ubuntu GPU and physical-pointer validation is pending.

## Start in Python or IPython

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

Run these lines in IPython and keep adding or moving objects. In a standalone script, add `viz.keep_running()` at the end and press Ctrl+C to finish. [Python and C++ example index](https://github.com/qqfly/frameviz/blob/main/examples/INVENTORY.md)

## Work with your own geometry

![FrameViz drawables and their Python and C++ APIs](https://raw.githubusercontent.com/qqfly/frameviz/138945679667a8361a3dcac35152da68482049e7/docs/media/drawables-overview.png)

- **Inspect your data in context.** Draw points, lines, meshes, coordinate frames, and labels together. Attach geometry to a sensor or robot link so it follows the parent pose. Open a second view for an independent camera. [Scene tree](https://github.com/qqfly/frameviz/blob/main/examples/python/05_scene/use_scene_tree.py) · [Multiple views](https://github.com/qqfly/frameviz/blob/main/examples/python/02_camera_views/use_multi_view.py)
- **Refresh a point cloud in place.** Call `batch = viz.update_points(cloud, next_positions)` with the next N×3 array. A pick carries `data_seq` and `point_index` so you can look up the point in the right batch.
- **Make the viewer an input to your program.** Click a point to look up its input array index. Drag a goal pose to recompute and redraw a path with your own code. Add sliders for interactive tuning. [Point picking](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_picking.py) · [Interactive trajectory](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_target_trajectory.py) · [Widgets](https://github.com/qqfly/frameviz/blob/main/examples/python/03_interaction/use_widget_panel.py)

The [SO-101 example](https://github.com/qqfly/frameviz/blob/main/examples/python/04_robotics/extra/README.md) combines mesh geometry, parent-relative poses, and joint sliders in one scene. The [robot wrist camera example](https://github.com/qqfly/frameviz/blob/main/examples/python/04_robotics/use_robot_wrist_camera.py) pairs the arm overview with a tool-mounted camera in two native windows.

## Embed the viewer in a Vue app

![A Vue slider sends a move through a C++ backend. Python attaches to the same view and moves the same box.](https://raw.githubusercontent.com/qqfly/frameviz/main/docs/media/vue-cpp-python-attach.webp)

The Vue slider moves a box in a scene created by C++. Python then attaches to the running view with `fv.connect()` and moves the same box again. The embedded viewport shows both updates. [Vue and C++ example](https://github.com/qqfly/frameviz/blob/main/examples/apps/simple_slider/README.md)

## Inspect a running scene

Keep the quick-start window open and run `print(viz.view_id)`. From a second Python terminal on the same Host, enter that ID when prompted. You can also use the View ID from a C++ program.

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

Each camera moves independently. Editing a 3D object changes it in both views. When finished, call `side.close()` and `source.close()`. The original program keeps its window. [Debugging examples](https://github.com/qqfly/frameviz/tree/main/examples/python/07_debugging)

Upgrade the SDK, Host and Viewer together. Version 0.6 cannot connect to a 0.5 runtime.

## Share a PNG or interactive HTML

Create a PNG from a temporary camera, even with no viewer window open. For a tutorial, export a standalone HTML scene with an optional precomputed pose animation. Readers can orbit the scene, play or seek the animation, and open the page offline in their browser. Both require `python -m pip install 'frameviz[capture]'` and `python -m playwright install chromium`. [PNG example](https://github.com/qqfly/frameviz/blob/main/examples/python/06_scene_output/save_png.py) · [Offline HTML example](https://github.com/qqfly/frameviz/blob/main/examples/python/06_scene_output/export_html.py)

[Python API reference](https://github.com/qqfly/frameviz/blob/main/docs/API_Definition.md) · [Distribution guide](https://github.com/qqfly/frameviz/blob/main/docs/PYTHON_DISTRIBUTION.md)
