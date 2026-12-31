# FrameViz

**0.7.0 preview** · [Install the local kit once](docs/CANDIDATE.md) for drawing, Timeline, URDF and Skeleton. Use `import frameviz as fv` for drawing and `from frameviz import tools as ft` when you need Tools. One C++ SDK supports [selective linking](packages/frameviz-tools/README.md). After release, `pip install frameviz` will include these tools.

[中文](README.zh-CN.md) · [Website](https://frameviz.qqfly.net/) · [Tutorials](https://frameviz.qqfly.net/docs/) · [Examples](examples/README.md) · [API contract](docs/API_Definition.md) · [Changelog](CHANGELOG.md)

**Plot and debug 3D data in Python or C++.** Keep your solver. Plot its output, choose a sample on a chart and inspect the matching pose.

- Start with [points and a ground plane](docs/ENVIRONMENT.md) using just the SDK.
- Try [a two-second path](examples/tools/README.md) with Tools. Why does it peak after half a second? No models needed.
- With a local model, compare the FR3 fingers or measure the G1 hand rise in the [robot labs](examples/tools/data/README.md).

**Multiple programs can inspect and update the same 3D scene.** Leave your program running and [connect from another terminal](#inspect-a-running-scene) to read world coordinates, move objects or add annotations.

A coding agent can use the same APIs to compare the scene with your code and help verify a fix.

[Quick start](#python-quick-start-on-macos-and-ubuntu) · [Inspect in the Viewer](docs/VIEWER_INSPECTION.md) · [Working with a coding agent](#working-with-a-coding-agent) · [Point cloud picking](https://frameviz.qqfly.net/docs/picking/#live) · [Trajectory editing in two views](https://frameviz.qqfly.net/docs/target_trajectory/#live)

**0.7.0 development preview** · [Workstation and sharing](docs/REMOTE.md) · [Inspect and copy](docs/VIEWER_INSPECTION.md) · [Agent handoff](#working-with-a-coding-agent)

1. Keep C++ Viz alive in manual mode. Connect Python to that View on the same Host. Bare paths refer to the workstation running the SDK.
2. Forward HTTP and WS over SSH, open your personal address privately and copy just the selected reference.
3. With approval, issue one timed invitation per colleague on a trusted network. This includes hidden content and future updates. Delivered data cannot be recalled.
4. Before changing jobs pause issuance, revoke on every affected View and wait for confirmation. Clearing keeps sharing active.

Public downloads below still target 0.6.0. To try 0.7.0, finish old debugging sessions and use the SDK, Host and Viewer from the same build. See [Windows x64 setup](docs/INSTALLATION.md#windows-x64-preview) and [migration notes](docs/COMPATIBILITY.md#using-the-070-candidate).

**Missing a model?** Open the scene tree at the top left, search for it and right-click for properties. Check visibility and loading on this page separately. A single click selects the item. Press **H** for shortcuts. The orientation axis is on by default. [Python options](examples/python/view_controls.py) · [C++ options](examples/cpp/view_controls.cpp)

## Interactive debugging examples

Select an image or title to try the demo in your browser. No installation required.

| [Why does one arm miss the table?](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [Why is the gap blocked?](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [Where is the largest tracking error?](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| --- | --- | --- |
| [![The blue outline matches the table, but the orange outline is offset](docs/media/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live) | [![A red sphere inside the gap beneath the basket handle](docs/media/debug-collision_geometry.png)](https://frameviz.qqfly.net/docs/collision_geometry/#live) | [![Planned and measured paths diverge in the middle](docs/media/debug-trajectory_error.png)](https://frameviz.qqfly.net/docs/trajectory_error/#live) |
| Switch coordinate frames to align the orange outline with the table. | Toggle the collision model above point 18. | Compare planned and measured heights with the slider. |
| [Python](examples/python/07_debugging/use_coordinate_mismatch.py) · [C++](examples/cpp/07_debugging/coordinate_mismatch/main.cpp) | [Python](examples/python/07_debugging/use_collision_geometry.py) · [C++](examples/cpp/07_debugging/collision_geometry/main.cpp) | [Python](examples/python/07_debugging/use_trajectory_error.py) · [C++](examples/cpp/07_debugging/trajectory_error/main.cpp) |

[Two-terminal walkthrough](examples/python/07_debugging/README.md): keep the C++ program running and attach from Python to measure both arms' table poses and toggle the transform live.

## Python quick start on macOS and Ubuntu

**FrameViz 0.6.0** · [PyPI](https://pypi.org/project/frameviz/0.6.0/) · [Runtimes and C++ SDKs](https://github.com/qqfly/frameviz/releases/tag/v0.6.0) · [Python and C++ examples (ZIP)](https://github.com/qqfly/frameviz/releases/download/v0.6.0/FrameViz-0.6.0-examples.zip)

Use the examples from your installed release. The 0.7 examples require the matching Host and SDK. [Upgrading from 0.5](docs/COMPATIBILITY.md#upgrading-to-06)

![Python commands on the left build and update the FrameViz scene on the right](docs/media/python-terminal-and-view.webp)

Open a view with `viz = fv.open()`, then add axes, a point cloud, and a box one command at a time. [Copy the commands from the recording](packages/frameviz-py/README.md#start-in-python-or-ipython).

Use Python 3.9 or newer on Apple Silicon macOS or Ubuntu 22.04 or 24.04 x86-64.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install frameviz
.venv/bin/python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

`pip install frameviz` includes the local Host and browser Viewer. `fv.open()` prefers a desktop app from the same FrameViz release and otherwise opens the browser. Use `viz.get_viewer_url()` privately on headless Ubuntu. The installed wheel can start the browser workflow offline.

In the standard Viewer, press **H** to open or close shortcut help when shortcuts are enabled.

For a native window, optionally run `.venv/bin/python -m frameviz install-host` and rerun the example. The command downloads and verifies the matching app when needed. See [installation](docs/INSTALLATION.md#optional-desktop-app).

Press Ctrl+C in the terminal to finish. Try [Hello World](examples/python/01_basic_primitives/hello_world.py) or browse the [example index](examples/README.md). See [Installation](docs/INSTALLATION.md) for Windows, C++, and source builds.

## What can I draw?

Explore point clouds, meshes, coordinate frames and trajectories in a desktop window, a browser or a Vue app.

![Drawable objects and their Python/C++ API names](docs/media/drawables-overview.png)

| Data or object | Python | C++ | Input |
|---|---|---|---|
| Coordinate frames | `add_axes` | `addAxes` | Length, radius, pose |
| Point clouds | `add_points` / `update_points` | `addPoints` / `updatePoints` | N×3 positions, optional RGB colors |
| Lines | `add_lines` | `addLines` | Positions, optional segment indices |
| Box, sphere, cylinder, cone, arrow, plane | `add_box`, `add_sphere`, … | `addBox`, `addSphere`, … | Dimensions, pose, color |
| Indexed meshes | `add_mesh` | `addMesh` | Vertices, triangle/polygon faces, optional normals and vertex/face colors |
| Model files | `load_mesh` | `loadMesh` | Local STL/DAE or web URL |
| Repeated primitives | `add_instances` | `addInstances` | Box/sphere/axes, per-instance positions, orientations, scales and RGB |
| World labels / screen overlays | `add_text_3d` / `add_text_2d` | `addText3D` / `addText2D` | Text, world position / pixel coordinates |

Coordinates and dimensions come from your application. Quaternions use **`[x, y, z, w]`**. See the [API contract](docs/API_Definition.md), [Python signatures](packages/frameviz-py/frameviz/viz.py), and [C++ signatures](packages/frameviz-cpp/include/frameviz/viz.hpp).

## Inspect a running scene

Start `.venv/bin/python` or IPython in one terminal, draw a blue box and leave the session open.

```python
import frameviz as fv

viz = fv.open()
box = viz.add_box(position=[0, 0, 0.5], color="#2563eb")
print(viz.view_id, viz.scene_id, box)
```

Save the following as `inspect_box.py`. In a second terminal, run `.venv/bin/python inspect_box.py` against the same local Host. Paste the three IDs when prompted. This reads a single snapshot and disconnects, leaving the original window open.

```python
from contextlib import closing
import frameviz as fv

view_id, scene_id, handle = input("View ID, scene ID, handle: ").split()
with closing(fv.connect(view_id=view_id)) as source:
    state = source.get_display_state(include_bounds=True)
    if state["scene_id"] != scene_id:
        raise RuntimeError("The View has switched scenes")
    obj = next(o for o in state["objects"] if o["handle"] == handle)
    print(obj["world_transform"]["position"], obj["world_bounds"])
```

The snapshot reports center `[0, 0, 0.5]` with the bottom face sitting right on `z = 0`. Move the cube in terminal 1 (`viz.set_transform(box, position=[1, 0, 0.5])`) and run `inspect_box.py` again—the same handle now reports `[1, 0, 0.5]`. The same pattern works when [inspecting a running C++ program from Python](examples/python/07_debugging/README.md).

In a standalone script, end with `viz.keep_running()` and press Ctrl+C to exit. IPython dispatches callbacks while you type. Use `viz.close()` when done. In browser mode, a new view can reuse the current page. If it shares an existing scene, it opens on a separate page by default. See [window modes](docs/INSTALLATION.md#python-on-macos-and-ubuntu) and [troubleshooting](docs/TROUBLESHOOTING.md).

### Working with a coding agent

Use frameviz-live 1.1.3 preview. Pick on your personal page, copy the line and give it to a separately authorized agent. The agent can connect afterwards. In one `get_display_state()` or `getDisplayState()` result match view, scene, binding exactly against nonempty `binding_epoch`, unique handle and type. Objects and whole groups have these five fields. For an item also verify the kind and zero-based range of `instance_index` or `point_index` and match `data_seq`. The pose and AABB describe the group. Historical readings cannot locate current items. Read the current pose on success. Stop on changed batch, missing object or window mismatch. Confirm the deployment and reselect. Replace legacy four- or six-field text with a new selection. If capability is missing, align versions first. References grant no access and cannot prove origin.

Picking one instance or point identifies an item within a group. Hiding, moving or deleting by handle affects the entire group. For an item-only request, verify a reliable item-level operation first. If unavailable, explain the limit and leave the scene unchanged. Require explicit consent for the whole group. Never rebuild a batch from partial data.

Open **Scene tree**, choose **Pick in scene**, and click the bin or point. If the panel is closed, choose **Properties**. Check the selected item and batch, then choose **Copy reference**. [See how to check a missing robot and hand off one item safely](docs/VIEWER_INSPECTION.md).

> The program reports a collision, but I can’t see it from here. Can you point it out in this window?

| Grasp pose displayed from IPython | Contact marked by Codex in the same window |
| --- | --- |
| ![UR5e gripper above the orange workpiece, close to the fixture](docs/media/ur5e-cell.png) | ![A red arrow points to the contact between a gripper finger and the stop](docs/media/ur5e-contact.png) |

In a UR5e grasp simulation, MuJoCo reported **2.5 mm** of lateral overlap between a finger and a stop. The contact was hard to see from the overview. The developer asked Codex to join the scene, zoom in and mark the contact with a red arrow.

Codex removed just the arrow. The developer raised the grasp height by 10 mm in IPython and saw **4 mm** of vertical clearance from the same angle. [Recording and model credits](docs/media/README.md#ur5e-contact)

Give a coding agent that can run Python locally the view ID, scene ID and handle printed by the box example. Keep the authenticated Viewer URL private. Ask the agent to check the position first.

> Does the box rest on the ground? Check its world position and bounds. Leave the camera, objects and files unchanged.

`fv.connect()` allows writes. Tell the agent when it may add a marker or move your camera. To keep the current camera in place, [open a second view](#shared-scene-independent-cameras). If a model fails to appear, [check its load status on the original page](docs/INSPECT.md#刚加的物体在哪里).

## Developer examples

These are real SDK → Host → viewer captures. Origin helper axes are hidden; the Axes drawing example and functional Gizmo handles remain visible. Basic scenes use synthetic data; SO-101 uses the credited external model with synthetic joint inputs. The recordings are not performance benchmarks. [Capture notes and source mapping](docs/media/README.md).

### Color, transparency, visibility, and pose

Hold onto the handle returned when creating an object to update its appearance, visibility, or pose in place:

```python
viz.set_color(box, (0.9, 0.25, 0.35))
viz.set_alpha(box, 0.25)
viz.set_visible(box, False)
viz.set_visible(box, True)
viz.set_transform(box, pos=(0.4, 0, 0.65))
# viz.remove(box) removes one object; viz.clear() clears the scene.
```

![Object appearance and state changes](docs/media/appearance.webp)

Examples: [colors and transparency](examples/python/01_basic_primitives/use_colors_and_transparency.py), [batch transforms](examples/python/05_scene/use_batch_transforms.py), [object lifecycle](examples/python/05_scene/use_object_lifecycle.py).

### Mesh data, vertex colors, and wireframe

Pass `float32` vertices and `uint32` triangle indices. Use `colors` for vertex/face RGB, or `color` for a uniform material. `set_color` switches to a uniform color without retaining the old vertex palette.

```python
mesh = viz.add_mesh(vertices, faces, colors=colors, smooth_shading=True)
viz.set_color(mesh, (0.2, 0.55, 0.8))
viz.set_render_mode("wireframe")  # View-level display mode
```

![Indexed mesh colors and wireframe](docs/media/mesh-colors.webp)

Try the [mesh color modes](examples/python/01_basic_primitives/use_mesh_color_modes.py),
[transparency and wireframe](examples/python/01_basic_primitives/use_mesh_transparency.py),
and [smooth shading](examples/python/01_basic_primitives/use_mesh_smooth_shading.py) examples.

### Instancing and batch updates

Use one handle for repeated primitives. Provided arrays replace their previous contents. The example updates positions, colors and the number of instances.

```python
h = viz.add_instances("box", positions=positions, size=(0.22, 0.22, 0.22), colors=colors)
viz.update_instances(h, positions=next_positions, colors=next_colors)
```

![Updating colored box instances](docs/media/instancing.webp)

Try the [instancing example](examples/python/01_basic_primitives/use_instancing.py).

### Picking and Gizmo events

Register callbacks, enable picking, and attach transform handles to a selected object. Python dispatches callbacks automatically on a dedicated background thread. Synchronous SDK calls are supported inside callbacks; protect state shared with your own threads. In IPython no lifetime call is needed. In a standalone script, use `keep_running()`. Set `auto_events=False` when your application needs to dispatch callbacks itself with `poll_events()`.

By default, input callbacks receive events from this view. To receive picks from other views of the same scene, replace the registration below with `viz.on_pick(picked, scope="scene")`. For changing point clouds, [match the picked index to its batch](docs/INSPECT.md#动态几何).

```python
viz.set_pick_config(enabled=True, mode="object", button=0, ctrl_modifier=False)
def picked(event):
    if event.get("handle"):
        viz.attach_gizmo(event["handle"], mask=0x07)  # Translation axes
viz.on_pick(picked)
viz.on_transform(lambda event: print(event))
```

![Actual pointer picking and Gizmo dragging](docs/media/picking-gizmo.webp)

Try the [Gizmo example](examples/python/03_interaction/use_gizmo.py) and [object or point picking](examples/python/03_interaction/use_picking.py).

### Shared scene, independent cameras

Pass a connected `viz` to open a top view on the same Host. Orbit one camera, then move the box from the first terminal. Both views show the move, but the cameras stay independent. Call `second.close()` when done.

```python
second = fv.open(title="Top view", share_scene=viz)
second.set_view_config(show_axes=False)
second.set_camera_view(eye=(0.01, 0, 8), target=(0, 0, 0.4), up=(0, 1, 0))
```

![Shared object updates in perspective and top views](docs/media/multi-view.webp)

Examples: [multiple views](examples/python/02_camera_views/use_multi_view.py) (use `--independent` for scene isolation), [camera controls and fit](examples/python/02_camera_views/use_camera_controls_fit_object.py).

### Models and text labels

The SDK reads files locally. Full HTTP(S) URLs load on each page. Use `viz.load_mesh(url="/assets/arm.stl")` for a web path. See [SSH, file migration and expiring guest invitations](docs/REMOTE.md).

```python
model = viz.load_mesh("model.stl", color=(0.2, 0.55, 0.8))
label = viz.add_text_3d("Loaded STL", pos=(0, 0, 1.5), color="black")
viz.update_text_3d(label, text="Updated", pos=(0.5, 0, 1.5))
viz.add_text_2d("Status: ready", x=32, y=540, color="black")
```

![STL URL loading with world labels and screen text](docs/media/labels-model.webp)

Try the [model and labels example](examples/python/01_basic_primitives/use_load_mesh_and_labels.py) with the bundled pyramid. See the [C++ command](examples/README.md#模型与文字).

### Vue controls → Python backend → 3D scene

Embed the viewer beside real application controls. This uses the existing [Simple Slider application](examples/apps/simple_slider/README.md): X/Y/Z sliders move the box, a fourth slider rotates it, and Reset restores its initial pose.

```vue
<ControlPanel :box-handle="boxHandle" @update-transform="handleUpdateTransform" />
<FrameVizViewer name="simple_slider_viewer" :view-id="viewId" />
```

The panel sends `set_box_pose` to the authenticated Python business backend, which calls `viz.set_transform(handle, pos=..., quat=...)`. The viewer renders the Host's updated scene. Host and business credentials are separate and supplied at runtime.

![Vue sliders moving and rotating an object through the Python backend](docs/media/vue-sliders.webp)

After source dependencies, the Python SDK and matching app/Host are available:

```sh
python -m pip install -r examples/apps/simple_slider/python/requirements.txt
pnpm --filter simple-slider-app build
python examples/apps/simple_slider/python/run_browser_demo.py
```

The launcher opens the local page with fresh temporary credentials; press Enter in its terminal to stop the demo. See [startup details and dataflow](examples/apps/simple_slider/README.md), [control panel](examples/apps/simple_slider/src/components/ControlPanel.vue), [Python backend](examples/apps/simple_slider/python/backend_simple_slider.py), and [Vue SDK](packages/frameviz-vue/README.md). The [minimal component example](examples/vue/README.md) remains available for initial embedding. The robot joint-control application is another integration example; its shipped public meshes are placeholder fixtures, not a physical robot model.

### SO-101 robot model and joint controls

Move **five SO-101 arm joints and the gripper** with FrameViz’s built-in sliders, then reset the pose. SO-101 is an officially supported [LeRobot platform](https://huggingface.co/docs/lerobot/so101).

![SO-101 arm joint sliders and gripper control in FrameViz](docs/media/so101-joint-controls.webp)

Model: [MuJoCo Menagerie SO-101](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/robotstudio_so101), fixed revision `98a70c569c4c1b6da467a20012f766ee1f8dc521`, [Apache-2.0 license](docs/media/LICENSE-so101-model.txt). The [Python demo](examples/python/04_robotics/extra/README.md) downloads the pinned model into a local cache on first use. The repository includes the demo code, recording and attribution.

The [SO-101 teaching example](examples/python/04_robotics/extra/README.md) runs without MuJoCo.

## C++ and further examples

C++ uses the same Host and object handles. Use `auto side = frameviz::Viz::open(*viz);` for an independent camera. Get the C++ SDK and examples ZIP from the [same release](https://github.com/qqfly/frameviz/releases) and follow the [CMake setup](docs/INSTALLATION.md#c-sdk).

Application examples include a [generated robot arm](examples/python/04_robotics/use_robot_arm.py), [instanced occupancy boxes](examples/python/01_basic_primitives/use_instancing.py), and [standalone applications](examples/apps/README.md).

### Explore more

- [Drag a target and redraw its path](examples/python/03_interaction/use_target_trajectory.py) or [mount a camera on the robot wrist](examples/python/04_robotics/use_robot_wrist_camera.py).
- [Save a PNG](examples/python/06_scene_output/save_png.py) or [export a standalone HTML scene](examples/python/06_scene_output/export_html.py) with orbit controls and animation playback. Both require the [capture extra and Chromium](docs/PYTHON_DISTRIBUTION.md#可选依赖和公开发行).
- Browse [28 paired Python and C++ examples](examples/INVENTORY.md) covering geometry, scene trees, interaction and 3D debugging.

## Build from source

Use Node.js 20+, pnpm 10, Python 3.9+, Rust, CMake, and a C++17 compiler. Network access is needed unless dependency caches are complete.

```sh
pnpm install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install -e 'packages/frameviz-py[dev]' build playwright websockets
node scripts/prepare_web_viewer_dist.mjs
pnpm --filter @frameviz/vue build
cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml
```

On Windows, replace `.venv/bin/python` with `.venv/Scripts/python.exe`. Run `.venv/bin/python tests/acceptance/demo.py` for an isolated scene. To include Vue, first run `pnpm --filter @frameviz/vue exec vite build --config vite.acceptance.config.mjs`, then pass `--vue-dist packages/frameviz-vue/dist-acceptance` to the demo. Stop with Ctrl+C.

For source development, start `cargo run --manifest-path packages/frameviz-server/Cargo.toml -- 9527`. It binds loopback and requires a token from its matching discovery record. [Installation](docs/INSTALLATION.md) describes SDK and runtime paths.

## Scope and support

The 0.7.0 source here still uses **protocol 0.7.0**. Upgrade all components together and rebuild C++ clients. The targets are Apple Silicon macOS and Ubuntu 22.04/24.04 x86-64. Physical Ubuntu GPU validation is pending.

Development is local by default. Issue read-only invitations only to authorized people on trusted networks. Guests receive hidden content and raw geometry. Windows x64 desktop support awaits hardware validation.

[Architecture](docs/ARCHITECTURE.md) · [Compatibility](docs/COMPATIBILITY.md) · [Validation](docs/VALIDATION.md) · [Release checks](docs/RELEASING.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

Copyright **qqfly**, [MIT](LICENSE). See [NOTICE](NOTICE) and [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES) for third-party attribution.

## Environment · 场景环境

`viz.set_environment("studio")` · `viz.set_ground(z=-0.78)` · [Python / C++ and migration / 迁移](docs/ENVIRONMENT.md)
