# FrameViz 示例

**先选数据 / Start with your data**

|输入 / Input|练习 / Exercise|先看 / Check first|
|---|---|---|
|XYZ|[基础 SDK / SDK](INVENTORY.md) · [地面 / Floor](../docs/ENVIRONMENT.md)|单位与方向 / Scale and orientation|
|时间与轨迹 / Timed path|[timeline_points](tools/README.md)|1 s → #71|
|实测与计划 / Measured and planned|[Tools · trajectory_error](tools/README.md)|#40 → +160 mm|
|关节或世界位姿 / Joints or world poses|[双连杆与外部 FK / Two links or external FK](tools/README.md)|末端 / Tool position|
|本地模型 / Local assets|[FR3 · G1](tools/data/README.md)|关节原点与相对高度 / Joint origins and relative height|

[0.7.0 本地安装、曲线回放与迁移 · Private kit, Tools and migration](../docs/CANDIDATE.md) · Unreleased. Use the local kit first. Public installation commands apply to released versions only.

另有 [Tools 双语言示例（5 组离线、FR3 与 G1 两组需独立模型）](tools/README.md)，与基础绘图共用一次安装。先试 timeline_points，在曲线峰值 #50 单步到 #51，核对高度从 1 变为 0.9996 m。原有 28 组 SDK 示例和 Vue、Apps 入口保持独立。

本目录包含 28 组配对的 Python／C++ 示例，以及 Vue 和应用案例。在 Apple 芯片 Mac 或 Ubuntu x86-64 上，安装 `frameviz` 后即可运行 Python 示例。`fv.open()` 会打开浏览器或已安装的同版本 App。无桌面时用 `viz.get_viewer_url()` 私下取址。[安装说明](../docs/INSTALLATION.md) · [Windows x64 离线预览](../docs/INSTALLATION.md#windows-x64-preview) · [故障排查](../docs/TROUBLESHOOTING.md)

**先核对版本。** 当前源码对应 0.7.0 开发预览，协议为 0.7.0。Windows x64 仍待验证。请在同一发行版中获取组件和示例。若仍在使用 0.5.2，请下载[对应版本示例](https://github.com/qqfly/frameviz/releases/tag/v0.5.2)。[升级说明](../docs/COMPATIBILITY.md#upgrading-to-06)

预览阶段请从本批源码运行。正式发行后也可以下载[同版本示例 ZIP](DOWNLOAD.md)。使用 PyPI 安装的 SDK 时，可运行 `python -m frameviz download-examples --output ./frameviz-examples`，然后进入解压目录。

[Python／C++ 案例清单](INVENTORY.md)列出 Python 和 C++ 的成对案例和运行入口，以及 Vue 和完整应用的运行路线。

## Python 入门顺序

先用已安装配套 SDK 的 Python，从仓库或示例包根目录运行。第一步可以在 IPython 逐行输入。

```python
import frameviz as fv

viz = fv.open()
box = viz.add_box()
viz.set_transform(box, position=[1, 0, 0])
```

窗口中的方块会移动。试完运行 `viz.close()`。写成独立脚本时，在末尾加 `viz.keep_running()`，回到终端按 Ctrl+C 退出。

| 想学什么 | 从哪里开始 | 运行后观察什么 |
| --- | --- | --- |
| 基础图元、颜色与文字 | [基础图元一览](python/01_basic_primitives/hello_world.py) | 场景中同时出现坐标轴、几何体和三维文字。 |
| 点云、线和网格 | [点云与网格](python/01_basic_primitives/use_pointcloud_mesh.py) · [索引线段](python/01_basic_primitives/use_lines_indices.py) | 用坐标数组绘制点和面，用索引控制哪些顶点相连。 |
| 一次绘制或更新大量重复对象 | [实例化](python/01_basic_primitives/use_instancing.py) | 多个盒子使用同一实例对象，随后可以批量更新。 |
| 点选和拖动 | [物体拾取](python/03_interaction/use_picking.py)（加 `--points` 观察点云索引） · [Gizmo](python/03_interaction/use_gizmo.py) | 选择物体、拖动手柄，或在终端读到单点索引与世界坐标。 |
| 滑条、精确输入和重置 | [滑条](python/03_interaction/use_scene_slider.py) · [完整面板](python/03_interaction/use_widget_panel.py) | 拖动或输入方块的位置。用 `--mode commit` 对比松手后更新。 |
| 相机和多个 View | [相机适配物体](python/02_camera_views/use_camera_controls_fit_object.py) · [共享场景](python/02_camera_views/use_multi_view.py)（加 `--app` 优先打开桌面窗口，加 `--independent` 使用独立场景） | 比较共享场景的不同视角与各自拥有对象的独立场景。 |
| 场景树和局部关节位姿 | [场景树](python/05_scene/use_scene_tree.py) · [三连杆](python/04_robotics/use_robot_arm.py) · [父子节点与改挂用法](../docs/SCENE_TREE.md#3-通用场景树与独立-camera-view) | 更新父节点后，子连杆跟随移动。 |
| 找不到刚加载的模型 | [模型与文字](python/01_basic_primitives/use_load_mesh_and_labels.py) · [检查原页面](../docs/INSPECT.md#刚加的物体在哪里) | 查询模型的加载状态和世界包围盒，区分加载失败与位置、尺寸问题。 |
| 查询显示状态 | [场景与相机查询](../docs/SCENE_TREE.md#6-显示状态查询截图与教程-html-导出) | 查看对象层级、位姿和相机参数。 |
| 排查三维算法 | [双臂桌面错位、碰撞几何与轨迹偏差](python/07_debugging/README.md) | 用 Python 接入运行中的 C++ 示例，核对同一块桌面在两侧的位姿和检测结果。 |
| 无窗口截图 | [生成 PNG](python/06_scene_output/save_png.py) | 从临时视角保存 `scene.png`，不打开交互窗口。 |
| 离线 HTML | [导出动画场景](python/06_scene_output/export_html.py) | 打开 `lesson.html` 后可以旋转视角、播放和拖动进度。 |
| 接入 Vue 应用 | [最小 Vue 嵌入](vue/README.md) · [Vue 滑条应用](apps/simple_slider/README.md) | 将 Viewer 放进现有页面，用应用控件更新三维场景。 |

截图和 HTML 导出需要 [`capture` 依赖及 Chromium](../docs/PYTHON_DISTRIBUTION.md)。准备好以后，在当前目录运行以下命令。

```bash
python examples/python/06_scene_output/save_png.py
python examples/python/06_scene_output/export_html.py
```

文件保存在运行命令时终端所在的目录。离线打开 HTML，点 Play 播放方块轨迹，勾选 Loop 连续播放。Loop 随新版 Viewer 提供，已有文件需要重新导出。

C++ 使用同一后台渲染器。在下面的 CMake 构建完成后，设置
`FRAMEVIZ_PYTHON` 为安装了配套 FrameViz SDK 与 `capture` 依赖的 Python 路径，再运行
`.cache/cpp-examples/bin/06_scene_output/save_png` 或 `.cache/cpp-examples/bin/06_scene_output/export_html`。

## 模型与文字

从仓库根目录任选一条。案例会加载内置的蓝色四棱锥。

```bash
python examples/python/01_basic_primitives/use_load_mesh_and_labels.py
python examples/python/01_basic_primitives/serve_sample_mesh.py --run \
  .cache/cpp-examples/bin/01_basic_primitives/load_mesh_and_labels
```

按 Enter 移动模型。三维文字随模型移动，屏幕文字保持原位。终端打印移动前后模型自身的世界包围盒，X 方向的两个边界都应增加 0.9。两种语言也都可以给模型案例直接传入自己的 STL 或 DAE 本地路径或完整 HTTP(S) URL。DAE 会按文件声明的单位换算，额外的 `scale` 在换算后生效。排查模型大小或加载失败时，参见[刚加的物体在哪里](../docs/INSPECT.md#刚加的物体在哪里)。

## 机械臂末端相机

[Python](python/04_robotics/use_robot_wrist_camera.py) 和 [C++](cpp/04_robotics/robot_wrist_camera/main.cpp) 示例使用同一场景的两个 FrameViz 原生窗口。拖动 **Robot overview** 中的 Shoulder、Elbow 和 Wrist 滑条，观察末端镜头如何扫过桌上的彩色标记。末端相机跟随关节移动，俯视窗口显示相机画面。回终端按 Enter 关闭两个窗口。

运行这个双窗口示例需要与 SDK 配套的 FrameViz 桌面 App。macOS 上要让两个 SDK 自动发现 App，可将 `FrameViz.app` 放在 `~/Applications` 或 `/Applications`。Python SDK 也支持通过 `python -m frameviz install-host` 安装的托管 App。Ubuntu 可通过发行版的 `.deb` 安装。安装后直接运行示例即可。[安装说明](../docs/INSTALLATION.md)

从仓库根目录运行 Python。C++ 先按下文配置 CMake，再构建相机示例。

```bash
python examples/python/04_robotics/use_robot_wrist_camera.py
cmake --build .cache/cpp-examples --config Release --target robot_wrist_camera
.cache/cpp-examples/bin/04_robotics/robot_wrist_camera
```

## 进阶案例

- [拖动目标并更新轨迹](python/03_interaction/use_target_trajectory.py)展示怎样使用拖动事件中的世界位姿，更新应用自己计算的路径。
- [SO-101](python/04_robotics/extra/README.md)把场景树、网格和原生控件用在同一个机械臂示例里。首次运行会缓存外部模型。

## C++ 示例

下载并解压[配套 C++ SDK](../docs/INSTALLATION.md#c-sdk)，从 SDK 目录运行一次 `./install-runtime.sh`。在仓库或示例包根目录运行以下命令，将路径替换为解压后的 SDK 目录。使用源码安装的 SDK 时可填 `$PWD/.local/sdk`。

```bash
cmake -S examples/cpp -B .cache/cpp-examples "-DCMAKE_PREFIX_PATH=/path/to/FrameViz SDK"
cmake --build .cache/cpp-examples --target hello_world
.cache/cpp-examples/bin/01_basic_primitives/hello_world
```

[案例清单](INVENTORY.md)列有各个 C++ 目标与对应的 Python 示例。

## Vue 与应用示例

- [最小 Vue 嵌入](vue/README.md)演示组件连接一个由 Python 创建的场景，以及卸载后恢复显示。
- [Vue 滑条应用](apps/simple_slider/README.md)提供浏览器启动器，可调节方块位置、旋转和复位。
- [六轴机器人应用](apps/urdf_robot/README.md)用网页关节滑条驱动合成机械臂，同时显示 Visual 与 Collision 两个 View。

应用启动前置条件与支持范围见[应用说明](apps/README.md)。
