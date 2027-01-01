# <img src="artwork/icons/128x128.png" width="36" height="36" alt=""> FrameViz

[![Python 3.9+ · C++17 · MIT](docs/media/platforms.svg)](docs/INSTALLATION.md)

**FrameViz is a lightweight 3D plotting library for debugging algorithms and building interactive applications in Python and C++.**

While your program runs, you can connect from another process, invite a colleague to inspect the scene, or let an AI agent check intermediate results and mark a problem in 3D.

**Prebuilt packages** · [macOS](https://frameviz.qqfly.net/docs/install/#s-macos) (Apple silicon) · [Ubuntu](https://frameviz.qqfly.net/docs/install/#s-ubuntu) 22.04 / 24.04 (x86-64, ARM64) · [Windows](https://frameviz.qqfly.net/docs/install/#s-windows) (x64)

[中文](README.zh-CN.md) · [Website](https://frameviz.qqfly.net/) · [Quick start](#quick-start) · [Tutorials](https://frameviz.qqfly.net/docs/) · [Examples](https://frameviz.qqfly.net/docs/examples/) · [API](https://frameviz.qqfly.net/api/)

[![FR3 tool path, G1 hand motion and point cloud picking with matching height plots](docs/media/frameviz-overview.webp)](docs/media/frameviz-overview.webp)

[FR3 tool path](https://frameviz.qqfly.net/docs/models/?lab=fr3_motion) · [G1 hand displacement](https://frameviz.qqfly.net/docs/models/?lab=g1_reach) · [Point cloud picking](https://frameviz.qqfly.net/docs/picking/) · [Demo data and model credits](docs/media/overview.md)

## Features

- **3D plotting** · Draw coordinate frames, primitives, point clouds, meshes and trajectories. Load STL and DAE models.
- **Interaction** · Pick points, drag targets and adjust parameters with sliders and buttons.
- **Live debugging** · Connect from another terminal, query poses and bounds, and inspect details in a separate view.
- **Robotics** · Load URDF models and update robot poses or skeletons from joint angles or external forward kinematics.
- **Timeline** · Select a time on a plot to inspect the corresponding pose in 3D.
- **Sharing** · Save a PNG, export an interactive offline HTML file or invite a colleague to a read-only live view.
- **Integration** · Display a scene in a native window, open it in a browser or embed it in a Vue application.

<a id="inspect-a-running-scene"></a>

## One scene, multiple programs and views

While a C++ program updates an object’s pose, connect to the same FrameViz Host from a Python session. You can read the object’s world coordinates, open a top view and mark the target without interrupting the C++ program.

<picture>
  <source media="(max-width: 640px)" srcset="docs/media/shared-scene-compact.svg">
  <img src="docs/media/shared-scene.svg" alt="A C++ program and a Python session connect to the same Host. Two views show the same blue cube and orange marker from different angles.">
</picture>

Moving the second camera leaves the original view unchanged. Add the orange marker to the scene and it appears in both views.

<a id="working-with-a-coding-agent"></a>

[Try two terminals](https://frameviz.qqfly.net/docs/inspect/) · [Connect Python to C++](https://frameviz.qqfly.net/docs/connect/) · [Work with an AI agent](https://frameviz.qqfly.net/docs/agent/)

## Quick start

### Python

```sh
pip install frameviz
```

```python
import frameviz as fv

viz = fv.open()
viz.add_axes()
viz.add_box(
    size=[0.5, 0.5, 0.5],
    pos=[0.7, 0, 0.25],
    color="#2563eb",
)
viz.keep_running()
```

You should see a blue cube beside the coordinate axes. Press Ctrl+C to stop the script. In IPython, omit `viz.keep_running()` and call `viz.close()` when you’re done.

The Python package includes the Host and browser Viewer. On a graphical desktop, `fv.open()` prefers a matching desktop app and otherwise opens a browser. On a headless server, [use SSH forwarding to view the scene in your local browser](https://frameviz.qqfly.net/docs/remote/).

Starting with 0.7.1, [Ubuntu ARM64](docs/UBUNTU_ARM64.md) uses the standalone Host and browser Viewer. No desktop app is required.

The Python package includes Timeline, URDF and Skeleton. Import them with `from frameviz import tools as ft`. To run the FR3 and G1 examples locally, [prepare the models separately](examples/tools/data/README.md).

### C++

Download the C++17 SDK for your platform from [Releases](https://github.com/qqfly/frameviz/releases/latest). The SDK runs without Python. Set `CMAKE_PREFIX_PATH` to the extracted directory and link the library to an existing target such as `my_app`.

```cmake
find_package(frameviz CONFIG REQUIRED)
target_link_libraries(my_app PRIVATE frameviz::cpp)
```

To use the bundled Host on macOS or Ubuntu, run `./install-runtime.sh` once from the SDK directory. On Windows, set `FRAMEVIZ_HOST_PATH` to the absolute path of `bin\frameviz-server.exe`. Use a fresh build directory when switching SDKs.

[Install or upgrade](https://frameviz.qqfly.net/docs/install/) · [Run your first example](https://frameviz.qqfly.net/docs/first/) · [Link optional Tools components](packages/frameviz-tools/README.md)

## Debugging examples

Select an image to try the example in your browser. No installation required.

| [Dual-arm coordinate frames](https://frameviz.qqfly.net/docs/coordinate_mismatch/) | [Collision and visual geometry](https://frameviz.qqfly.net/docs/collision_geometry/) | [Trajectory tracking error](https://frameviz.qqfly.net/docs/trajectory_error/) |
| :---: | :---: | :---: |
| [![The right arm reports an offset table pose](docs/media/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/docs/coordinate_mismatch/) | [![Collision geometry under a basket handle](docs/media/debug-collision_geometry.png)](https://frameviz.qqfly.net/docs/collision_geometry/) | [![The planned and measured paths diverge](docs/media/debug-trajectory_error.png)](https://frameviz.qqfly.net/docs/trajectory_error/) |

[Browse all 36 paired Python and C++ examples](examples/INVENTORY.md)

## Development

<a id="build-from-source"></a>

[Build from source](docs/BUILD.md) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

## License

[MIT](LICENSE) © qqfly · [Notices](NOTICE) · [Third-party licenses](THIRD_PARTY_LICENSES)
