# FrameViz

One installation includes drawing, Timeline, URDF and Skeleton. Start with `import frameviz as fv`. Add `from frameviz import tools as ft` for playback and robot models.

FrameViz brings interactive 3D visualization to Python scripts and IPython. Plot point clouds, meshes, coordinate frames and trajectories as you work.

Leave your program running and connect from another terminal to inspect a pose or mark a point in the same scene. A coding agent can use the same Python API. FrameViz also works with C++ programs through a separate SDK.

[Interactive tutorials](https://frameviz.qqfly.net/docs/) · [Python and C++ examples](https://github.com/qqfly/frameviz/tree/v0.7.1/examples) · [Upgrading to 0.7](https://github.com/qqfly/frameviz/blob/v0.7.1/docs/COMPATIBILITY.md#using-frameviz-071)

## Try a debugging example

Select an image or title to try the demo in your browser. No installation required.

| [Why does one arm miss the table?](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [Why is the gap blocked?](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [Where is the largest tracking error?](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| --- | --- | --- |
| [![Table outlines in two coordinate frames](https://frameviz.qqfly.net/results/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [![A test sphere under a basket handle](https://frameviz.qqfly.net/results/debug-collision_geometry.png)](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [![Planned and measured paths](https://frameviz.qqfly.net/results/debug-trajectory_error.png)](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| [Python source](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/07_debugging/use_coordinate_mismatch.py) | [Python source](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/07_debugging/use_collision_geometry.py) | [Python source](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/07_debugging/use_trajectory_error.py) |

## Install

Ubuntu ARM64 (22.04/24.04) joins the wheel targets in 0.7.1. The `manylinux_2_35_aarch64` wheel contains the standalone Host and browser Viewer. Use `fv.WindowMode.Manual` on a station with no display, and keep the Viewer link private. There is no ARM64 Linux desktop package.

Use the wheel for your operating system and architecture. Check the [release files](https://github.com/qqfly/frameviz/releases) for available platforms before installing.

Use a fresh Python 3.9+ environment. To reproduce the examples in this version, use the matching SDK and example archive.

```sh
python -m pip install frameviz
```

The wheel includes the Python SDK, local Host and browser Viewer. You can start offline after installation. `fv.open()` uses a matching desktop app if available. Otherwise it opens a browser or stays manual on headless Linux. Use `viz.get_viewer_url()` privately.

- **Optional native window on macOS and Ubuntu x86-64:** run `python -m frameviz install-host` once to download and verify the matching desktop app ([offline setup](https://github.com/qqfly/frameviz/blob/v0.7.1/docs/INSTALLATION.md#optional-desktop-app)).
- **C++ interop:** install the companion [C++ SDK](https://github.com/qqfly/frameviz/releases) to share the same Host and live scenes with Python.
- **Upgrading to 0.7:** protocol 0.7 is incompatible with 0.6—upgrade the SDKs, Host, and Viewer together and rebuild C++ clients.

Testing on Ubuntu hardware with a physical mouse and GPU is still pending.

## Plot a trajectory with Tools

From 0.7.0 the same installation includes Timeline, URDF and Skeleton. Basic plots can still use only `import frameviz as fv`. No ROS installation or robot runtime is required.

```python
from frameviz import tools as ft

tl = ft.Timeline([0.0, 0.5, 2.0])
tl.points("tip", [[0, 0, 0], [0.5, 0, 1], [1, 0, 0]])
tl.curve("height", [0, 1, 0], unit="m")
tl.show()
```

Select the peak to inspect the second sample at 0.5 s. For a robot, try the [offline two-link model](https://github.com/qqfly/frameviz/tree/v0.7.1/examples/tools) with `ft.urdf` or pass parent-child pairs to `ft.skeleton`. FR3 and G1 model assets are separate.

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

In IPython you can keep updating objects interactively. In a standalone script, finish with `viz.keep_running()` and press Ctrl+C to exit.

## Inspect a running scene

Keep the first session open and print `viz.view_id`. From a second Python terminal, connect to the same Host using that ID. You can also use a view ID printed by a C++ program.

```python
import frameviz as fv

source = fv.connect(view_id=input("View ID: ").strip())
print(source.describe_scene(include_bounds=True))
```

This returns object names, world poses, and available bounds without disturbing the original window. For a missing STL or DAE asset, query `source.get_model_status([handle])` in the original view. A second view loads the file again.

Need a different camera angle without moving the main viewport? Open a second view on the same scene:

```python
side = fv.open(share_scene=source, title="Inspection")
side.set_camera_view(eye=[0, 0, 6], target=[0, 0, 0], up=[0, 1, 0])
```

Cameras stay independent while 3D objects stay shared across both views. Call `side.close()` and `source.close()` when you're done—the original program keeps its window.

### Working with a coding agent

In a [recorded UR5e simulation](https://github.com/qqfly/frameviz#working-with-a-coding-agent), MuJoCo reported 2.5 mm of overlap. The developer asked Codex to point out the contact. Codex checked the displayed pose, moved the camera and drew an arrow in the same FrameViz window. It then removed only the arrow so the developer could check the next pose from the same angle.

For a read-only first step, ask the agent to check the box from the example above.

> Does the box rest on the ground? Check its world position and bounds. Leave the camera, objects and files unchanged.

Give the agent the view ID, scene ID and box handle from `print(viz.view_id, viz.scene_id, box)`. Keep the authenticated Viewer URL private. `fv.connect()` allows writes, so agree on any edits or camera changes first.

## Run the examples locally

Download the matching [Python and C++ examples](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/INVENTORY.md) into a fresh folder and run the two-arm coordinate example:

```sh
python -m frameviz download-examples --output ./frameviz-examples
python frameviz-examples/examples/python/07_debugging/use_coordinate_mismatch.py
```

Follow the [two-terminal guide](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/07_debugging/README.md) to read both arms' table poses from another Python prompt before and after fixing the transform.

## Work with your own geometry

![FrameViz drawables and their Python and C++ APIs](https://raw.githubusercontent.com/qqfly/frameviz/138945679667a8361a3dcac35152da68482049e7/docs/media/drawables-overview.png)

- **Keep geometry organized in frames:** combine points, lines, meshes, axes, and labels in one scene tree, mount child objects to a sensor or robot link, and open extra cameras when needed ([scene tree](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/05_scene/use_scene_tree.py) · [multiple views](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/02_camera_views/use_multi_view.py)).
- **Stream point clouds in place:** call `batch = viz.update_points(cloud, next_positions)` with the next N×3 array; pick events carry both `data_seq` and `point_index` so you can look up the right batch reliably.
- **Turn the viewport into an interactive input:** click a point to recover its array index, drag a goal handle to recompute a trajectory in Python, or add sliders for live parameter tuning ([picking](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/03_interaction/use_picking.py) · [trajectory](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/03_interaction/use_target_trajectory.py) · [widgets](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/03_interaction/use_widget_panel.py)).

For larger scenes, see the [SO-101 arm demo](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/04_robotics/extra/README.md) (meshes, parent frames, and joint sliders) and the [robot wrist camera example](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/04_robotics/use_robot_wrist_camera.py) (overview + wrist-mounted camera in two native windows).

## Embed the viewer in a Vue app

![A Vue slider sends a move through a C++ backend. Python attaches to the same view and moves the same box.](https://raw.githubusercontent.com/qqfly/frameviz/main/docs/media/vue-cpp-python-attach.webp)

The Vue slider moves a box in a scene created by C++. Python then attaches to the running view with `fv.connect()` and moves the same box again. The embedded viewport shows both updates. [Vue and C++ example](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/apps/simple_slider/README.md)

## Share a PNG or interactive HTML

Create a PNG from a temporary camera, even with no viewer window open. For a tutorial, export a standalone HTML scene with an optional precomputed pose animation. Readers can orbit the scene, play or seek the animation, and open the page offline in their browser. Both require `python -m pip install 'frameviz[capture]'` and `python -m playwright install chromium`. [PNG example](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/06_scene_output/save_png.py) · [Offline HTML example](https://github.com/qqfly/frameviz/blob/v0.7.1/examples/python/06_scene_output/export_html.py)

[Python API reference](https://github.com/qqfly/frameviz/blob/v0.7.1/docs/API_Definition.md) · [Distribution guide](https://github.com/qqfly/frameviz/blob/v0.7.1/docs/PYTHON_DISTRIBUTION.md)
