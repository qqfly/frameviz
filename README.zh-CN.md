# <img src="artwork/icons/128x128.png" width="36" height="36" alt=""> FrameViz

[![Python 3.9+ · C++17 · MIT](docs/media/platforms.svg)](docs/INSTALLATION.md)

**FrameViz 是面向算法调试和应用开发的轻量级三维绘图库，支持 Python 和 C++。**

程序运行期间，其他程序、开发者或 AI Agent 也可以接入同一场景，查看中间结果、调整参数，或在三维视图中标出问题。

**预编译包适用平台**　[macOS](https://frameviz.qqfly.net/zh/docs/install/#s-macos)（Apple 芯片） · [Ubuntu](https://frameviz.qqfly.net/zh/docs/install/#s-ubuntu) 22.04 / 24.04（x86-64、ARM64） · [Windows](https://frameviz.qqfly.net/zh/docs/install/#s-windows)（x64）

[English](README.md) · [官网](https://frameviz.qqfly.net/zh/) · [快速开始](#快速开始) · [教程](https://frameviz.qqfly.net/zh/docs/) · [示例库](https://frameviz.qqfly.net/zh/docs/examples/) · [API](https://frameviz.qqfly.net/zh/api/)

[![FR3 末端轨迹、G1 右手抬升和点云逐点拾取，曲线显示对应的高度或高度变化](docs/media/frameviz-overview.webp)](docs/media/frameviz-overview.webp)

[FR3 末端轨迹](https://frameviz.qqfly.net/zh/docs/models/?lab=fr3_motion) · [G1 抬手](https://frameviz.qqfly.net/zh/docs/models/?lab=g1_reach) · [点云拾取](https://frameviz.qqfly.net/zh/docs/picking/) · [素材来源](docs/media/overview.md)

## 主要功能

- **三维绘图**　绘制坐标系、几何体、点云、网格和轨迹，加载 STL 和 DAE 模型。
- **交互控制**　拾取数据点、拖动目标，用滑条和按钮调整程序参数。
- **协作调试**　从另一个终端接入，查询对象位姿和包围盒，在独立视图中检查细节。
- **机器人可视化**　加载 URDF，使用关节角或外部正运动学结果更新模型与骨架。
- **Timeline**　在曲线上选中一个时刻，查看三维场景中对应的姿态。
- **导出与分享**　保存 PNG、导出可交互的离线 HTML，或邀请同事实时查看只读场景。
- **应用集成**　在桌面窗口或浏览器中查看场景，也可以将三维视图嵌入 Vue 应用。

<a id="检查正在运行的场景"></a>

## 一个场景，多个程序和视图

C++ 程序正在更新物体的位置。此时，你可以从另一个终端用 Python 接入同一个 FrameViz Host，读取物体的世界坐标，另开一个俯视图，标出目标位置。C++ 程序可以继续运行。

<picture>
  <source media="(max-width: 640px)" srcset="docs/media/shared-scene-compact.zh-CN.svg">
  <img src="docs/media/shared-scene.zh-CN.svg" alt="C++ 程序和 Python 终端连接同一个 Host。两个视图从不同角度显示同一个蓝色方块和橙色标记。">
</picture>

两个视图共享场景，各自控制相机。用 Python 添加的橙色标记会同时出现在两个视图中，调整俯视图的角度不会改变原视图。

<a id="与-coding-agent-协作"></a>

[双终端练习](https://frameviz.qqfly.net/zh/docs/inspect/) · [跨语言联调](https://frameviz.qqfly.net/zh/docs/connect/) · [与 AI Agent 协作](https://frameviz.qqfly.net/zh/docs/agent/)

## 快速开始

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

运行脚本后，你会看到坐标轴和一个蓝色方块。按 Ctrl+C 结束脚本。在 IPython 中逐行运行时，省略 `viz.keep_running()`，结束时调用 `viz.close()`。

Python 包自带 Host 和浏览器版 Viewer。有图形桌面时，`fv.open()` 优先使用同版本的桌面应用，未安装时打开浏览器。在无桌面的服务器上，可以[通过 SSH 在本机浏览器中查看场景](https://frameviz.qqfly.net/zh/docs/remote/)。

从 0.7.1 起，[Ubuntu ARM64](docs/UBUNTU_ARM64.md) 使用独立 Host 和浏览器版 Viewer，无需安装桌面应用。

Timeline、URDF 和 Skeleton 已包含在 Python 包中，通过 `from frameviz import tools as ft` 导入。运行 FR3 和 G1 示例需[另行准备模型](examples/tools/data/README.md)。

### C++

从[发行页](https://github.com/qqfly/frameviz/releases/latest)下载对应平台的 C++17 SDK，无需安装 Python。将 `CMAKE_PREFIX_PATH` 指向 SDK 解压目录，在已有的 CMake 目标（这里以 `my_app` 为例）中链接绘图库。

```cmake
find_package(frameviz CONFIG REQUIRED)
target_link_libraries(my_app PRIVATE frameviz::cpp)
```

首次使用随包提供的 Host 时，macOS 和 Ubuntu 用户在 SDK 目录中运行 `./install-runtime.sh`。Windows 用户将 `FRAMEVIZ_HOST_PATH` 设为 `bin\frameviz-server.exe` 的绝对路径。更换 SDK 后，请使用新的构建目录。

[安装与升级](https://frameviz.qqfly.net/zh/docs/install/) · [运行第一个示例](https://frameviz.qqfly.net/zh/docs/first/) · [链接 Tools](packages/frameviz-tools/README.md)

## 调试案例

点击图片，在浏览器中操作示例，无需安装。

| [双臂坐标系变换](https://frameviz.qqfly.net/zh/docs/coordinate_mismatch/) | [碰撞模型与视觉模型](https://frameviz.qqfly.net/zh/docs/collision_geometry/) | [轨迹跟踪误差](https://frameviz.qqfly.net/zh/docs/trajectory_error/) |
| :---: | :---: | :---: |
| [![右臂测得的桌面位置偏离实际桌面](docs/media/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/zh/docs/coordinate_mismatch/) | [![篮筐提手下方的碰撞几何体](docs/media/debug-collision_geometry.png)](https://frameviz.qqfly.net/zh/docs/collision_geometry/) | [![规划与测量轨迹在中段分开](docs/media/debug-trajectory_error.png)](https://frameviz.qqfly.net/zh/docs/trajectory_error/) |

[浏览全部 36 组 Python 与 C++ 示例](examples/INVENTORY.md)

## 开发与贡献

<a id="build-from-source"></a>

[源码构建](docs/BUILD.zh-CN.md) · [架构说明](docs/ARCHITECTURE.md) · [贡献指南](CONTRIBUTING.md) · [更新日志](CHANGELOG.md) · [安全反馈](SECURITY.md)

## 许可证

[MIT](LICENSE) © qqfly · [第三方声明](NOTICE) · [第三方许可证](THIRD_PARTY_LICENSES)
