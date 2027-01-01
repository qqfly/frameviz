# FrameViz 示例包 / Examples ZIP

[安装与迁移 / Install and upgrade](../docs/INSTALLATION.md) · [按数据选例 / Choose a lesson](README.md)

两种语言共用 `FrameViz-0.7.1-examples.zip`。先与同一版本的 `SHA256SUMS` 核对，再解压到新目录。`source-manifest.json` 列出每个文件的摘要和对应源码标识。

Both languages use the same ZIP. Verify the archive against the matching release checksums and extract it into a new directory. The manifest records individual files and the source reference.

另有 [5 组离线及 2 组独立模型 Tools 双语言示例](tools/README.md)，与基础绘图共用一次安装。原有 28 组 SDK 示例和 Vue、Apps 入口保持独立。

从 [GitHub Release](https://github.com/qqfly/frameviz/releases) 下载配套示例 ZIP 和 `SHA256SUMS`。包里有配对的 Python／C++ 示例、CMake 和合成点云。从解压目录的根目录运行以下命令。[案例清单](INVENTORY.md)

Download the matching examples ZIP and `SHA256SUMS` from the [GitHub Release](https://github.com/qqfly/frameviz/releases). The ZIP includes paired Python/C++ examples, CMake files and a sample point cloud. Run commands from the unpacked ZIP root. [Example index](INVENTORY.md)

## Python

Ubuntu ARM64 用户请参阅[本地安装及 SSH](../docs/UBUNTU_ARM64.md)。On headless Ubuntu, use `examples/tools/python/urdf_pose.py --no-window` for the first check.

在已安装 `frameviz==0.7.1` 的虚拟环境里，从示例包根目录运行。Run from the ZIP root with the Python interpreter that has the matching FrameViz version installed.

```sh
python examples/python/01_basic_primitives/hello_world.py
python examples/python/03_interaction/use_scene_slider.py
python examples/python/01_basic_primitives/use_pcd_pointcloud.py
```

## C++

将下面的路径替换为[解压后的 SDK 根目录](../docs/INSTALLATION.md#c-sdk)。在 macOS 或 Linux 上设置 `FRAMEVIZ_HOST_PATH` 为该目录下的 `bin/frameviz-server` 绝对路径即可。

Set `CMAKE_PREFIX_PATH` to the extracted SDK root. For a cold start on macOS or Linux set `FRAMEVIZ_HOST_PATH` to its `bin/frameviz-server`. Use an SDK built for your toolchain.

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
