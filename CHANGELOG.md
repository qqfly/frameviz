# Changelog

## [0.7.1](https://github.com/qqfly/frameviz/releases/tag/v0.7.1)

- Add a native Ubuntu 22.04 ARM64 build and same-batch 22.04/24.04 consumer checks. The single Python wheel includes the standalone Host, Viewer and Tools. One relocatable C++ SDK supports selective linking.
- Verify Linux ELF architecture and the ARM64 manylinux floor. Reject mismatched Linux SDK targets and mixed static archives.
- Linux Timeline can hand off a private link file without a display. Existing URL receivers take precedence. The wire protocol stays at 0.7.0.

## [0.7.0](https://github.com/qqfly/frameviz/releases/tag/v0.7.0)

- Install FrameViz once. Use `from frameviz import tools as ft` for Timeline, URDF and Skeleton. Existing plots import only the core. The single C++ SDK exposes the same tools via `find_package(frameviz CONFIG REQUIRED COMPONENTS timeline skeleton urdf)`. Link only what you use. Switch from an earlier private preview in a fresh environment.

- [安装与迁移 / Installation and migration](docs/CANDIDATE.md). Choose Technical, Studio or Minimal and inspect time series with the included Tools. 场景共享环境与地面，二维联动示例新增独立模型实验。

- Find a missing model in the [Viewer](docs/VIEWER_INSPECTION.md). Check inherited visibility and page-specific loading independently. Right-click for properties, or copy a selected point or instance for someone working on the same Host.
- Use a collapsible, read-only scene tree with branch lines and numbered badges for siblings with the same name. The orientation axis is transparent. Press **H** for shortcut help. Position, quaternion and world AABB tables use five decimal places. Lengths are in metres.
- Open a View on a [remote workstation](docs/REMOTE.md). Grant separate, expiring read-only invitations while the program is running. Each guest controls their own camera. Clearing the scene keeps invitations active. Revoke before switching jobs.
- The Windows x64 wheel includes a standalone Host. The optional MSI uses WebView2. The two Vue examples can also run in dedicated Tauri windows.
- **Migration** — Protocol 0.7.0 is incompatible with 0.6. Use matching components for the new capabilities. Bare mesh paths now refer to files on the SDK machine. For an existing relative web resource, use Python `url=` or C++ `frameviz::WebUrl`. See [compatibility](docs/COMPATIBILITY.md#using-the-070-candidate).

## [0.6.0](https://github.com/qqfly/frameviz/releases/tag/v0.6.0) · 2026-12-17

### Inspect a running scene

- Open a second camera on the same Host with `fv.open(share_scene=viz)` or `Viz::open(*viz)`. Frame a robot and its visible descendants without moving the original camera.
- Find out why a model is missing. `get_model_status` and `getModelStatus` report loading status, failure or world bounds on the original page, even if you connected later.
- Replace a point cloud in place. Match a picked point or instance to its data batch, filter a subtree and compare poses from a single [display state](docs/INSPECT.md).
- Try [three debugging examples](examples/python/07_debugging/README.md) in Python and C++. Connect Python to a running C++ scene or keep a rejected measurement in a separate scene.

### Upgrading from 0.5

- Upgrade the SDKs, Host and Viewer together and rebuild C++ clients. [Protocol 0.6](docs/COMPATIBILITY.md#upgrading-to-06) rejects 0.5 peers.
- Input callbacks now follow one View. Use `scope="scene"` or `EventScope::Scene` for cross-view input. The creator must opt in to let another client switch its active View to a different scene.
- Shared browser Views open separately by default. Cameras are independent, but edits to 3D objects still affect all Views of the scene.
- C++ `loadMesh` and explicit mesh scales in either SDK now respect COLLADA file units. Remove any extra `0.001` used to compensate for ignored millimetres. Python with `scale=None` and unitless STL files are unchanged.

### Fixes

- Repeated mesh URLs no longer block rendering, camera fitting or screenshots. Camera transitions can finish when animation frames pause but timers still run.
- Clean up the new C++ View if its window fails to open.
- Give WebView2 time to start on Windows before the C++ SDK falls back to a browser.
- Restore picking settings on reconnect and report the selected instance index and its transformed surface normal.

## 0.5.2

- Add a robot wrist camera example in Python and C++. The arm and the live camera view open in two native windows.
- Make zoom-to-cursor respect the near and far clip planes of point clouds.
- Make the standalone Host handle shutdown signals as soon as clients can discover it.

## 0.5.1 (2026-12-10)

- The Python wheel includes a Host and browser Viewer. A matching desktop App takes priority when installed. To get the App, run `python -m frameviz install-host`.
- Prebuilt C++ SDK archives include the headers, CMake package, and standalone runtime. Python and C++ can start the same runtime installation.
- `install-host` shows download progress and the failing URL. `runtime-info` shows the selected local runtime and its version.
- Runtime installation accepts cache directories reached through a symbolic link.
- Clear and refill an instanced occupancy map without replacing its scene object.
- Mount a View on a scene node, use calibrated perspective or orthographic projection, and capture the camera and scene at the same instant. Set the field of view through `set_camera_view()` in Python or `setCameraView()` in C++.
- Fix startup of the C++ screenshot and HTML export worker.
- Get the current View’s local browser URL and subscribe to Viewer connection changes.

## 0.5.0

### New

- Build rigid scene trees in Python and C++. Reparent objects without moving them, and give each View its own camera.
- Pick points by their index and world position. A chunked point cloud still has one object ID.
- Add sliders, buttons, and five other scene controls. Numeric sliders support exact input and commit on release.
- Inspect scene objects, poses, and camera settings.
- Save a [PNG screenshot](examples/python/06_scene_output/save_png.py) from a temporary camera, even with no window open, from Python or C++.
- Export [standalone HTML](examples/python/06_scene_output/export_html.py) that works offline, with orbit controls and optional precomputed pose animation, from Python or C++.
- Attach to a running local app or share a revocable, read-only LAN link.

### Improved

- Learn the same 24 tasks from paired [Python and C++ examples](examples/INVENTORY.md).
- C++ examples can start an installed FrameViz runtime on macOS, Linux, or Windows. Both SDKs handle callbacks in the background.
- The [SO-101 demo](examples/python/04_robotics/extra/README.md) downloads its model with progress, reuses the local cache, and runs without MuJoCo. The [Vue slider demo](examples/apps/simple_slider/README.md) starts with one command.

### Fixed

- Browser refresh keeps the active scene and View IDs. Ctrl+C clears the retired scene and controls.
- Camera queries and screenshots agree with the rendered View. Wireframe and object materials survive selection changes.
- View shortcuts, Vue grid and axes, and C++ Viewer readiness now reflect the current state.
- Invalid Gizmo bindings are rejected. Slow LAN viewers and exiting SDK launchers no longer interrupt other active clients.

The 0.5 SDK requires a 0.5 runtime. See [known limits and compatibility](docs/COMPATIBILITY.md) and [examples](examples/README.md).

## 0.5.0rc1 (2026-11-17)

- Apple Silicon preview on [PyPI](https://pypi.org/project/frameviz/0.5.0rc1/). One wheel installs the Python SDK and the signed, notarized FrameViz App. `fv.open()` opens the desktop window.

## 0.4.0 previews

- 2026-11-09 private preview: welcome on the first manual launch only; closing it keeps the Host available, with the guide accessible from Help.
- Python discovers verified installed macOS bundles and starts them in the background without an App-path variable; SDK-owned and manually launched Hosts retain separate lifetimes.
- The 2026-11-09 and 2026-11-08 previews retain package/protocol version 0.4.0. Use the dated preview and checksums, and explicitly reinstall the new Python wheel when upgrading.
- Independent project identity, MIT license, qqfly copyright, and retained third-party notices.
- Source-only distribution manifests, synthetic fixtures, reproducible artwork, and local-prefix installation.
- Authenticated Host/viewers and separate example business-channel credentials.
- Scene-scope validation, atomic batch updates, shared buffer cleanup, and viewer lifecycle restoration.
- Protocol 0.4.0 required across all components; unsupported or omitted command versions fail explicitly.
