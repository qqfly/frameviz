# FrameViz 示例包 / Examples ZIP

从 [GitHub Release](https://github.com/qqfly/frameviz/releases/tag/v0.5.1) 下载配套示例 ZIP 和 `SHA256SUMS`。包里有 24 组 Python／C++ 示例、CMake 和合成点云。从解压目录的根目录运行以下命令。[案例清单](INVENTORY.md)

Download the matching examples ZIP and `SHA256SUMS` from the [GitHub Release](https://github.com/qqfly/frameviz/releases/tag/v0.5.1). The ZIP includes 24 paired Python/C++ examples, CMake files and a sample point cloud. Run commands from the unpacked ZIP root. [Example index](INVENTORY.md)

## Python

在 Apple 芯片 Mac 或 Ubuntu x86-64 的虚拟环境运行 `python -m pip install frameviz==0.5.1`，然后使用同一环境运行示例。Windows 使用[试用环境](../docs/INSTALLATION.md#windows-x64-trial)。

On Apple Silicon macOS or Ubuntu x86-64, run `python -m pip install frameviz==0.5.1` in your virtual environment and use that interpreter for the examples. On Windows use the [trial setup](../docs/INSTALLATION.md#windows-x64-trial).

```sh
python examples/python/01_basic_primitives/hello_world.py
python examples/python/03_interaction/use_scene_slider.py
python examples/python/01_basic_primitives/use_pcd_pointcloud.py
```

## C++

先在[解压的 C++ SDK](../docs/INSTALLATION.md#c-sdk)目录运行 `./install-runtime.sh`。用 SDK 的路径替换 `/path/to/FrameViz SDK`。PowerShell 中可填写如 `C:\FrameViz SDK` 的路径。带 `--config Release` 的命令也适用于 Visual Studio 多配置生成器。

Run `./install-runtime.sh` from the [unpacked C++ SDK](../docs/INSTALLATION.md#c-sdk), then point `CMAKE_PREFIX_PATH` at the SDK directory. With a Visual Studio generator, use the x64 developer environment and an x64 MSVC SDK. The Windows path can be `C:\FrameViz SDK`.

```sh
cmake -S examples/cpp -B .cache/cpp-examples "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK" -DCMAKE_BUILD_TYPE=Release
cmake --build .cache/cpp-examples --config Release --target hello_world scene_slider pcd_pointcloud
```

```sh
./.cache/cpp-examples/bin/01_basic_primitives/hello_world
./.cache/cpp-examples/bin/03_interaction/scene_slider
./.cache/cpp-examples/bin/01_basic_primitives/pcd_pointcloud
```

Visual Studio 的可执行文件位于各类别的 `Release` 子目录，例如 `.cache\cpp-examples\bin\01_basic_primitives\Release\hello_world.exe`。两种语言的点云案例都可直接读取包内默认素材。

With Visual Studio, the executables are in each category's `Release` directory, for example `.cache\cpp-examples\bin\01_basic_primitives\Release\hello_world.exe`. Both point cloud examples use the provided synthetic file by default.

## Optional examples / 可选案例

- [PNG 和离线 HTML / PNG and offline HTML](../docs/SCENE_TREE.md#6-显示状态查询截图与教程-html-导出) 使用 Python SDK 的 `capture` 依赖和 Chromium。C++ 运行前需把 `FRAMEVIZ_PYTHON` 指向该 Python 环境。Both SDKs use the optional Python/Chromium renderer. For C++, set `FRAMEVIZ_PYTHON` to that environment's interpreter.
- [SO-101](python/04_robotics/extra/README.md) 首次运行按需下载并校验模型。C++ 使用同一 Python helper 生成模型描述。The first run downloads and verifies the model. The C++ example uses the same Python helper to generate the model description.
- [Vue 和完整应用 / Vue and full applications](apps/README.md) 使用完整仓库或对应开发套件。Use the repository workspace or the corresponding devkit.
