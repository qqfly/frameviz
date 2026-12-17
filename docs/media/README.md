# README media

The English and Chinese READMEs share the PNG catalogue, example stills and short WebP loops.
Use the examples below to reproduce the operations. [The manifest](manifest.json)
records file hashes and capture provenance. Newer clips identify their Host
build per file. The catalogue, appearance clip and Vue slider clip retain
their previous captures.

| Media | Teaching example |
| --- | --- |
| Drawable objects | [Hello World](../../examples/python/01_basic_primitives/hello_world.py) |
| Python terminal and live View | [PyPI quick start](../../packages/frameviz-py/README.md#start-in-python-or-ipython) |
| Appearance | [Color and transparency](../../examples/python/01_basic_primitives/use_colors_and_transparency.py), [batch poses](../../examples/python/05_scene/use_batch_transforms.py), [object lifecycle](../../examples/python/05_scene/use_object_lifecycle.py) |
| Mesh colors and wireframe | [Mesh colors](../../examples/python/01_basic_primitives/use_mesh_color_modes.py), [mesh transparency and wireframe](../../examples/python/01_basic_primitives/use_mesh_transparency.py) |
| Instance updates | [Instancing](../../examples/python/01_basic_primitives/use_instancing.py) |
| Picking and Gizmo | [Gizmo](../../examples/python/03_interaction/use_gizmo.py) |
| Shared scene | [Multiple Views](../../examples/python/02_camera_views/use_multi_view.py) |
| Model and labels | [Model and labels](../../examples/python/01_basic_primitives/use_load_mesh_and_labels.py), [local STL server](../../examples/python/01_basic_primitives/serve_sample_mesh.py) |
| Vue sliders | [Simple Slider application](../../examples/apps/simple_slider/README.md) |
| Python attaches to a C++ scene | [Simple Slider C++ backend](../../examples/apps/simple_slider/README.md#try-the-c-backend-in-the-same-browser-app) and [Python attach test](../../tests/acceptance/test_app_examples.py) |
| SO-101 joints | [SO-101 with `--controls`](../../examples/python/04_robotics/extra/README.md) |

## Interactive debugging examples

The three `debug-*.png` files are the opening views of the website’s
[coordinate](https://frameviz.qqfly.net/docs/coordinate_mismatch/#live),
[collision](https://frameviz.qqfly.net/docs/collision_geometry/#live) and
[trajectory](https://frameviz.qqfly.net/docs/trajectory_error/#live) demos.
They use synthetic data. The browser computes the examples locally.
[Run the corresponding Python and C++ programs](../../examples/python/07_debugging/README.md)
to inspect a live scene across processes.

## UR5e contact

`ur5e-cell.png` and `ur5e-contact.png` come from a recorded IPython and
Codex session with FrameViz App 0.5.1 and a prepared simulation. The prompt
is paraphrased. The recording used scripted terminal input and compressed
waiting time. The application used Mink for inverse kinematics and MuJoCo
for contact calculations. FrameViz displayed the pose and annotation.
The overlap and gap refer to different directions at two individual poses.
The simulation did not check the path between them.

The UR5e visuals come from MuJoCo Menagerie via the Mink mirror.
The simulation used a simplified gripper and fixture.
[Model credits and license](LICENSE-ur5e-model.txt). No model files are included.

## Capture settings

Hide the origin axes and grid, keep intentional Axes objects and Gizmo
handles visible, and frame the complete subject in the real Viewer. Use a
stable view and a white background. Capture the before and after states,
or the pointer motion when it explains the operation. Use synthetic data for
the basic scenes. Export a short 960×600 WebP and inspect it in a browser.

The terminal clip uses a wider split layout. It shows text echoed by a live
Python terminal alongside the browser View opened by that session. The
capture fixes the camera and hides the viewer's origin axes and grid.

In the PyPI clip, a pointer drag sends input through the Vue app to the C++
backend. A Python client then attaches by View ID and calls `set_transform`
on the same box handle. The viewport redraws both changes. The slider is
owned by the Vue app and keeps its last input. The recording adds a caption
with the Python commands, hides the diagnostic labels, and adjusts the
camera and scene aids for clarity.

## SO-101 external model

The model is The Robot Studio SO-101 from the
[pinned MuJoCo Menagerie revision](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/robotstudio_so101).
Its [Apache-2.0 license](LICENSE-so101-model.txt) is retained here. Model
files are downloaded to a cache outside the repository. The recording uses
the teaching example's native joint sliders and reset.
