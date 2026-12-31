# SO-101 display demo

Use the matching FrameViz 0.7.0 SDK and standalone Host. For offline use, supply the authorized local XML and assets as shown below. Omitting the XML requests a download.

本批使用 0.7.0 SDK 与同批 Host。离线时显式传入已获准的 XML 路径，保留相邻 assets 目录。C++ 使用描述文件，首次从 XML 生成该文件的辅助程序需要 Python。

 Run this command from the repository or examples ZIP root in your FrameViz Python environment.

```bash
python examples/python/04_robotics/extra/so101_display.py --controls
```

The first run downloads about 17 MB from the
[pinned MuJoCo Menagerie revision](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/robotstudio_so101).
The terminal shows the current file and overall download progress. Network errors report the file that failed. A later run resumes with the missing or damaged files.
The cache contains `so101.xml`, its referenced STL files and the upstream Apache-2.0 license.
The default location is `~/.cache/frameviz/models/robotstudio_so101/<revision>/`. If `XDG_CACHE_HOME` is set, it replaces `~/.cache`. Use `--cache-dir /path/to/cache` to choose a different cache root. Later runs check file sizes and SHA-256. A complete cache works offline.

To download the model on its own, run `python examples/python/04_robotics/extra/so101_model.py`. It prints the local XML path. To use an existing local copy of the pinned model, pass its XML explicitly and keep the referenced `assets/` directory alongside it.

```bash
python examples/python/04_robotics/extra/so101_display.py /path/to/robotstudio_so101/so101.xml --controls
```

Drag a joint slider or enter an exact angle in radians. Click a link to print its name. Use Reset pose to restore the starting pose.

The demo reads the fixed model's link tree and visual meshes, then applies a local hinge rotation when a slider changes. FrameViz composes the child poses and draws the meshes and camera primitives. It runs with the FrameViz Python SDK and its NumPy dependency. MuJoCo is used by the optional reference test. The pinned model has a fixed gripper body and one moving jaw.

## C++ with the same cached model

Build the C++ examples as shown in the [examples index](../../../README.md).
The Python utility reads the pinned XML once and writes its body, hinge and
geometry descriptions. The C++ example builds the scene and handles the
sliders. Both use the same local STL files.

```sh
model="$(python examples/python/04_robotics/extra/so101_model.py)"
description="$(mktemp)"
python examples/python/04_robotics/extra/so101_display.py "$model" --describe > "$description"
.cache/cpp-examples/bin/04_robotics/so101_display "$description" "$(dirname "$model")/assets"
rm "$description"
```

Move a slider, check the gripper or a link, and try Reset pose. Press Enter
in the C++ terminal or Ctrl+C in the Python terminal to close the scene.
