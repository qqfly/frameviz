# FrameViz

**0.7.0 预览** · [安装一次](docs/CANDIDATE.md)即可绘图、回放曲线、加载 URDF 和显示骨架。绘图用 `import frameviz as fv`，需要时再写 `from frameviz import tools as ft`。同一份 C++ SDK [按需链接](packages/frameviz-tools/README.md)。正式发行后只需 `pip install frameviz`。

[English](README.md) · [官网](https://frameviz.qqfly.net/zh/) · [教程](https://frameviz.qqfly.net/zh/docs/) · [示例源码](examples/README.md) · [API 约定](docs/API_Definition.md) · [更新日志](CHANGELOG.md)

**用 Python 或 C++ 绘制和调试三维数据。** 保留已有算法，画出它算出的点云或轨迹。点一下曲线上的峰值，就能看到对应时刻的姿态。

- 只有坐标时，用基础 SDK 对照[网格和实体地面](docs/ENVIRONMENT.md)。
- 用内置 Tools 沿着[两秒的轨迹](examples/tools/README.md)找顶点。为什么只过去半秒就到最高处了？不用下载模型。
- 已有获准模型时，做[机器人练习](examples/tools/data/README.md)，量 FR3 两指间距或 G1 右手抬升量。

**多个程序可以同时查询和修改同一个三维场景。** 原程序保持运行时，你可以从[另一个终端接入](#检查正在运行的场景)，读取对象的世界坐标、调整位姿或添加标注。

Coding Agent 也能通过这些接口接入，结合项目代码和场景数据，协助排查问题、验证修改。

[快速开始](#在-macos-和-ubuntu-上快速开始) · [在 Viewer 中检查场景](docs/VIEWER_INSPECTION.zh-CN.md) · [与 Coding Agent 协作](#与-coding-agent-协作) · [点云拾取](https://frameviz.qqfly.net/zh/docs/picking/#live) · [双视图轨迹交互](https://frameviz.qqfly.net/zh/docs/target_trajectory/#live)

**0.7.0 开发预览** · [工作站与分享](docs/REMOTE.zh-CN.md) · [检查与引用](docs/VIEWER_INSPECTION.zh-CN.md) · [Agent 交接](#与-coding-agent-协作)

1. 工作站用配套 C++ SDK 手动开窗并保留 Viz。Python 在同一 Host 接入原 View，裸路径从工作站读取。
2. 本人用 SSH 转发 HTTP 和 WS 两个端口，私下打开本人地址，选取对象并只复制引用。
3. 经批准给可信网络中的同事各发一份限时邀请。隐藏内容及后续更新也会交付，已发数据无法追回。
4. 应用换工单先暂停签发，再撤销所有相关 View 的邀请并等确认。清屏不会停止分享。

下方正式下载仍为 0.6.0。试用 0.7.0 时，请使用同批 SDK、Host 和 Viewer，先结束旧的调试会话。参见 [Windows x64 安装](docs/INSTALLATION.md#windows-x64-preview) 和 [版本迁移](docs/COMPATIBILITY.md#using-the-070-candidate)。

**找不到刚加载的模型？** 展开左上角的场景树，搜索对象并右键查看属性。分别检查显示状态和本页加载状态。单击只选中，按 **H** 查看快捷键。右上角方位轴默认显示。[Python 配置示例](examples/python/view_controls.py) · [C++ 配置示例](examples/cpp/view_controls.cpp)

## 交互调试案例

点击图片或标题即可在浏览器中试用，无需安装。

| [为什么只有右臂漏检桌面？](https://frameviz.qqfly.net/zh/docs/coordinate_mismatch/#live) | [有空隙，为什么还报碰撞？](https://frameviz.qqfly.net/zh/docs/collision_geometry/#live) | [轨迹在哪一段偏差最大？](https://frameviz.qqfly.net/zh/docs/trajectory_error/#live) |
| --- | --- | --- |
| [![左臂的蓝框与灰色桌面重合，右臂的橙框偏离桌面](docs/media/debug-coordinate_mismatch.png)](https://frameviz.qqfly.net/zh/docs/coordinate_mismatch/#live) | [![红球位于篮子提手下方的开口处](docs/media/debug-collision_geometry.png)](https://frameviz.qqfly.net/zh/docs/collision_geometry/#live) | [![蓝色计划轨迹与橙色实测轨迹在中段分开](docs/media/debug-trajectory_error.png)](https://frameviz.qqfly.net/zh/docs/trajectory_error/#live) |
| 转换坐标，观察橙框是否对齐桌面。 | 切换碰撞模型，检查 18 号点。 | 拖动滑条，对比计划与实测高度。 |
| [Python](examples/python/07_debugging/use_coordinate_mismatch.py) · [C++](examples/cpp/07_debugging/coordinate_mismatch/main.cpp) | [Python](examples/python/07_debugging/use_collision_geometry.py) · [C++](examples/cpp/07_debugging/collision_geometry/main.cpp) | [Python](examples/python/07_debugging/use_trajectory_error.py) · [C++](examples/cpp/07_debugging/trajectory_error/main.cpp) |

[双终端调试示例](examples/python/07_debugging/README.md)：让 C++ 程序继续运行，在另一个终端用 Python 接入同一视图，实时读出左右臂的桌面位姿并切换坐标系选项。

## 在 macOS 和 Ubuntu 上快速开始

**FrameViz 0.6.0** · [PyPI](https://pypi.org/project/frameviz/0.6.0/) · [运行时与 C++ SDK](https://github.com/qqfly/frameviz/releases/tag/v0.6.0) · [Python 与 C++ 示例包（ZIP）](https://github.com/qqfly/frameviz/releases/download/v0.6.0/FrameViz-0.6.0-examples.zip)

请按安装的版本选择示例。0.6 示例需要配套的 Host 和 SDK。[从 0.5 升级](docs/COMPATIBILITY.md#upgrading-to-06)

![左侧逐行输入 Python 命令，右侧的 FrameViz 场景随之更新](docs/media/python-terminal-and-view.webp)

用 `viz = fv.open()` 打开空场景，再逐行画出坐标系、点云和方块。[复制动图中的命令](packages/frameviz-py/README.md#start-in-python-or-ipython)。

在 Apple 芯片 Mac 或 x86-64 Ubuntu 22.04／24.04 上使用 Python 3.9 或更新版本。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install frameviz
.venv/bin/python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

`pip install frameviz` 已包含本机 Host 和浏览器 Viewer。`fv.open()` 优先使用发行版本相同的桌面 App，否则打开浏览器。无桌面时用 `viz.get_viewer_url()` 私下取址。安装完成后，浏览器方式可以离线启动。

在标准 Viewer 中，启用快捷键后，按 **H** 可展开或收起快捷键帮助。

如需原生窗口，可额外运行 `.venv/bin/python -m frameviz install-host`，然后重跑示例。需要下载时，命令会获取并校验配套 App。见[安装说明](docs/INSTALLATION.md#optional-desktop-app)。

在终端按 Ctrl+C 结束。接着可以运行 [Hello World](examples/python/01_basic_primitives/hello_world.py)，或查看[示例目录](examples/README.md)。Windows、C++ 和源码构建见[安装指引](docs/INSTALLATION.md)。

## 可以绘制什么？

FrameViz 支持点云、网格、坐标系和运动轨迹等三维数据，可在桌面窗口、浏览器或 Vue 应用中显示和交互。

![绘制对象及对应的 Python/C++ API](docs/media/drawables-overview.png)

| 数据或对象 | Python | C++ | 输入方式 |
|---|---|---|---|
| 坐标系 | `add_axes` | `addAxes` | 长度、半径、位姿 |
| 点云 | `add_points` / `update_points` | `addPoints` / `updatePoints` | N×3 坐标，可选 RGB 颜色 |
| 线段 | `add_lines` | `addLines` | 顶点，可选线段索引 |
| 盒、球、圆柱、圆锥、箭头、平面 | `add_box`、`add_sphere` 等 | `addBox`、`addSphere` 等 | 尺寸、位姿、颜色 |
| 索引网格 | `add_mesh` | `addMesh` | 顶点、三角形/多边形面，可选法线和逐顶点/逐面颜色 |
| 模型文件 | `load_mesh` | `loadMesh` | 本地 STL、DAE 或网页 URL |
| 重复图元 | `add_instances` | `addInstances` | 盒/球/坐标系，逐实例位置、四元数、缩放和 RGB |
| 三维标注 / 屏幕文字 | `add_text_3d` / `add_text_2d` | `addText3D` / `addText2D` | 文字、世界坐标 / 屏幕像素坐标 |

坐标与尺寸由你的应用提供；四元数按 **`[x, y, z, w]`** 排列。输入约定见 [API 文档](docs/API_Definition.md)，具体语言签名见 [Python](packages/frameviz-py/frameviz/viz.py) 与 [C++](packages/frameviz-cpp/include/frameviz/viz.hpp)。

## 检查正在运行的场景

在第一个终端用 `.venv/bin/python` 或 IPython 画一个蓝色方块，保留会话和窗口。

```python
import frameviz as fv

viz = fv.open()
box = viz.add_box(position=[0, 0, 0.5], color="#2563eb")
print(viz.view_id, viz.scene_id, box)
```

将下方代码保存为 `inspect_box.py`。在第二个终端运行 `.venv/bin/python inspect_box.py`，按提示粘贴刚才打印的三个标识。两边要连接同一个本地 Host。代码只读一次场景快照，查完断开连接，原窗口继续运行。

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

输出显示方块中心在 `[0, 0, 0.5]`，底面正好贴着 `z = 0`。回到第一个终端执行 `viz.set_transform(box, position=[1, 0, 0.5])`，再跑一次 `inspect_box.py`：同一个句柄的中心已经更新为 `[1, 0, 0.5]`。同样的办法也可以用来[从 Python 检查运行中的 C++ 程序](examples/python/07_debugging/README.md)。

独立脚本在末尾调用 `viz.keep_running()`，按 Ctrl+C 结束。IPython 中可直接继续输入，结束时调用 `viz.close()`。使用浏览器时，普通视图可复用当前页面，共享场景的新视图默认另开一页。详见[窗口模式](docs/INSTALLATION.md#python-on-macos-and-ubuntu)与[故障排查](docs/TROUBLESHOOTING.md)。

### 与 Coding Agent 协作

配套预览 frameviz-live 1.1.3。在本人页点选，复制整行，再交给另行获准的 Agent。可以复制后才连接。用 `get_display_state()` 或 `getDisplayState()` 一次核对 view、scene、binding 与非空 `binding_epoch` 原串相等、唯一 handle 和 type。普通对象和整组只有这五项。单项还要核对 `instance_index` 或 `point_index` 的类型、零基范围和 `data_seq`。属性卡的位姿与 AABB 属于整组。历史读数不能定位当前项。匹配后重读当前位姿。换批、对象消失或窗口不符就停下，核对现场后重选。旧四项或六项请用新版重选。缺少字段支持时先配齐版本。引用不授予权限，也不证明来源。

点中一个实例或点只定位组内单项。按句柄隐藏、移动或删除会影响整组。只处理单项时，先核实有可靠的单项操作。做不到就说明限制，保持场景不变。整组操作须获明确授权，切勿用不完整数据重建整批。

要指明某只料箱或某个点，打开 **场景树**，选择 **点击选取**，单击目标。如果面板尚未打开，点 **属性**。核对选中项和批次后，点 **复制对象引用**。[查看机器人排障与单项引用交接步骤](docs/VIEWER_INSPECTION.zh-CN.md)。

> 程序报告碰撞，但我从这个角度看不清。能在当前窗口里帮我标出来吗？

| IPython 中的抓取姿态 | Codex 在同一窗口标出接触点 |
| --- | --- |
| ![UR5e 夹爪位于橙色工件上方，全景中挡块紧贴夹指](docs/media/ur5e-cell.png) | ![红色箭头指向夹指与挡块的接触处](docs/media/ur5e-contact.png) |

在 UR5e 抓取仿真中，MuJoCo 算出夹指与挡块横向重叠 **2.5 mm**。全景里很难看清接触位置。开发者请 Codex 接入当前场景，切到特写并用红箭头标记接触点。

确认位置后，Codex 只撤下箭头。开发者在 IPython 中将抓取高度提高 10 mm，在同一视角下看到了 **4 mm** 的竖直间隙。[实录说明与模型来源](docs/media/README.md#ur5e-contact)

在本机试用时，把方块示例打印的视图 ID、场景 ID 和对象句柄交给能运行本地 Python 的 Agent。不要发送带令牌的私有 Viewer 链接。先请 Agent 核对方块的位置。

> 方块的底面在地面上吗？请核对世界坐标和包围盒，先别动相机、对象或文件。

`fv.connect()` 允许写入场景。需要添加标注或移动原相机时，请明确告诉 Agent 可以改动什么。想保留原窗口的视角，可以[另开一个共享场景的视图](#共享场景与独立相机)。如果[刚加载的外部模型看不见](docs/INSPECT.md#刚加的物体在哪里)，先查询原页面的加载状态。

## 开发者功能案例

下面是实际 SDK → Host → Viewer 的短动图。采集时隐藏世界原点的辅助轴；主动绘制的 Axes 图元和交互需要的 Gizmo 手柄仍保留。基础场景使用合成数据；SO-101 使用有来源声明的外部模型与合成关节输入。动图不构成性能测试。[采集规范与源码对应](docs/media/README.md)。

### 颜色、透明度、显隐与位姿

创建对象时保留返回的句柄，后续即可原地更新外观、显隐和位姿：

```python
viz.set_color(box, (0.9, 0.25, 0.35))
viz.set_alpha(box, 0.25)
viz.set_visible(box, False)
viz.set_visible(box, True)
viz.set_transform(box, pos=(0.4, 0, 0.65))
# viz.remove(box) 删除单个对象；viz.clear() 清空场景。
```

![对象外观和状态更新](docs/media/appearance.webp)

对应示例：[颜色与透明度](examples/python/01_basic_primitives/use_colors_and_transparency.py)、[批量变换](examples/python/05_scene/use_batch_transforms.py)、[对象生命周期](examples/python/05_scene/use_object_lifecycle.py)。

### 网格输入、顶点颜色与线框

传入 `float32` 顶点和 `uint32` 三角形索引。`colors` 提供逐顶点/逐面 RGB，`color` 提供统一材质颜色。调用 `set_color` 会切换为统一颜色，不保留之前的顶点调色数据。

```python
mesh = viz.add_mesh(vertices, faces, colors=colors, smooth_shading=True)
viz.set_color(mesh, (0.2, 0.55, 0.8))
viz.set_render_mode("wireframe")  # 整个视图的显示模式
```

![网格颜色和线框切换](docs/media/mesh-colors.webp)

运行[网格颜色模式](examples/python/01_basic_primitives/use_mesh_color_modes.py)、[透明度和线框](examples/python/01_basic_primitives/use_mesh_transparency.py)或[平滑着色](examples/python/01_basic_primitives/use_mesh_smooth_shading.py)。

### 实例化与批量更新

用一个句柄管理重复图元，一次更新位置与颜色；传入的数组整体替换对应数据，也可更改实例数量。

```python
h = viz.add_instances("box", positions=positions, size=(0.22, 0.22, 0.22), colors=colors)
viz.update_instances(h, positions=next_positions, colors=next_colors)
```

![彩色盒子实例的批量更新](docs/media/instancing.webp)

运行[实例化案例](examples/python/01_basic_primitives/use_instancing.py)。

### 拾取与 Gizmo 事件

注册回调、启用拾取，为选中的对象附加平移/旋转手柄。Python 默认在独立后台线程中自动执行回调，回调内可以同步调用 SDK。与应用其他线程共享状态时，需要应用自行同步。在 IPython 中无需保持运行的调用；独立脚本用 `keep_running()`。需要自带主循环时，可设 `auto_events=False`，再用 `poll_events()` 手动分发。

默认只处理本视图的输入。要同时接收同场景其他视图的点选，将下方注册语句换成 `viz.on_pick(picked, scope="scene")`。点云持续更新时，按[命中批次](docs/INSPECT.md#动态几何)查找原始点。

```python
viz.set_pick_config(enabled=True, mode="object", button=0, ctrl_modifier=False)
def picked(event):
    if event.get("handle"):
        viz.attach_gizmo(event["handle"], mask=0x07)  # 允许三个方向平移
viz.on_pick(picked)
viz.on_transform(lambda event: print(event))
```

![真实鼠标拾取及 Gizmo 拖拽](docs/media/picking-gizmo.webp)

运行 [Gizmo 案例](examples/python/03_interaction/use_gizmo.py)或[物体与点云拾取案例](examples/python/03_interaction/use_picking.py)。

### 共享场景与独立相机

传入已连接的 `viz`，在同一 Host 上新开俯视图。试试旋转其中一个视图，再从原终端移动方块。相机各自独立，三维对象的修改同步显示。检查完用 `second.close()` 关闭俯视图。

```python
second = fv.open(title="Top view", share_scene=viz)
second.set_view_config(show_axes=False)
second.set_camera_view(eye=(0.01, 0, 8), target=(0, 0, 0.4), up=(0, 1, 0))
```

![透视与俯视窗口中的共享对象更新](docs/media/multi-view.webp)

对应示例：[多视图](examples/python/02_camera_views/use_multi_view.py)（加 `--independent` 对照场景隔离）、[相机控制与适配对象](examples/python/02_camera_views/use_camera_controls_fit_object.py)。

### 模型与文字标注

裸路径从调用端读取，完整 HTTP(S) 由每页请求。网页相对地址改用 `viz.load_mesh(url="/assets/arm.stl")`。见[个人 SSH、模型迁移和限时只读邀请](docs/REMOTE.zh-CN.md)。

```python
model = viz.load_mesh("model.stl", color=(0.2, 0.55, 0.8))
label = viz.add_text_3d("Loaded STL", pos=(0, 0, 1.5), color="black")
viz.update_text_3d(label, text="Updated", pos=(0.5, 0, 1.5))
viz.add_text_2d("Status: ready", x=32, y=540, color="black")
```

![STL URL 加载、三维标注与屏幕文字](docs/media/labels-model.webp)

运行[模型与标注案例](examples/python/01_basic_primitives/use_load_mesh_and_labels.py)，默认加载内置四棱锥。[C++ 运行指令](examples/README.md#模型与文字)

### 用 Vue 滑条控制 Python 场景

[Simple Slider 示例](examples/apps/simple_slider/README.md) 将 Viewer 放在控制面板旁。拖动 X、Y、Z 滑条移动方块，用第四个滑条旋转方块。点击“重置”恢复初始位姿。

```vue
<ControlPanel :box-handle="boxHandle" @update-transform="handleUpdateTransform" />
<FrameVizViewer name="simple_slider_viewer" :view-id="viewId" />
```

控制面板向经过认证的 Python 业务后端发送 `set_box_pose`，后端调用 `viz.set_transform(handle, pos=..., quat=...)`，Viewer 显示 Host 更新后的场景。Host 与业务通道使用独立凭据，由启动流程在运行时提供。

![Vue 滑条通过 Python 后端控制对象位移和旋转](docs/media/vue-sliders.webp)

准备好源码依赖、Python SDK 和匹配的 App/Host 后：

```sh
python -m pip install -r examples/apps/simple_slider/python/requirements.txt
pnpm --filter simple-slider-app build
python examples/apps/simple_slider/python/run_browser_demo.py
```

启动器会打开带有临时凭据的本地页面；在启动终端按 Enter 结束本次演示。参见[启动说明与交互链路](examples/apps/simple_slider/README.md)、[控制面板](examples/apps/simple_slider/src/components/ControlPanel.vue)、[Python 后端](examples/apps/simple_slider/python/backend_simple_slider.py)和 [Vue SDK](packages/frameviz-vue/README.md)。[最小组件接入示例](examples/vue/README.md)仍保留，便于初次嵌入。机器人关节应用是另一类接入示例，其当前公开模型为占位几何，并非真实物理机器人模型。

### SO-101 机械臂模型与关节控件

通过 FrameViz 原生滑条控制 **SO-101 的五个手臂关节和夹爪**，点击重置恢复初始姿态。SO-101 是 [LeRobot 官方支持的平台](https://huggingface.co/docs/lerobot/so101)。

![FrameViz 中的 SO-101 关节滑条与夹爪控制](docs/media/so101-joint-controls.webp)

模型来自 [MuJoCo Menagerie SO-101](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/robotstudio_so101)，固定版本 `98a70c569c4c1b6da467a20012f766ee1f8dc521`，采用 [Apache-2.0 许可](docs/media/LICENSE-so101-model.txt)。[Python 示例](examples/python/04_robotics/extra/README.md) 首次运行时将固定版本的模型下载到本地缓存。仓库收录示例代码、演示 WebP 和来源声明。

运行 [SO-101 教学案例](examples/python/04_robotics/extra/README.md) 无需 MuJoCo。

## C++ 与更多案例

C++ SDK 使用同一 Host 和对象句柄。用 `auto side = frameviz::Viz::open(*viz);` 打开另一个机位。在[同一发行版](https://github.com/qqfly/frameviz/releases)下载配套的 C++ SDK 和示例 ZIP，按 [CMake 安装说明](docs/INSTALLATION.md#c-sdk)接入。

应用场景还包括[合成机械臂](examples/python/04_robotics/use_robot_arm.py)、[占据格实例](examples/python/01_basic_primitives/use_instancing.py)和[独立应用](examples/apps/README.md)。

### 继续探索

- [拖动目标和轨迹](examples/python/03_interaction/use_target_trajectory.py)或用[腕部相机](examples/python/04_robotics/use_robot_wrist_camera.py)跟随机械臂末端。
- [导出 PNG](examples/python/06_scene_output/save_png.py) 或[可旋转、可播放动画的离线 HTML](examples/python/06_scene_output/export_html.py)。两者都需要[截图依赖和 Chromium](docs/PYTHON_DISTRIBUTION.md#可选依赖和公开发行)。
- [28 组 Python／C++ 配对示例](examples/INVENTORY.md)涵盖绘图、场景树、交互和三维算法调试。

## 从源码构建

需要 Node.js 20+、pnpm 10、Python 3.9+、Rust、CMake 与 C++17 编译器。依赖缓存不完整时需要网络。

```sh
pnpm install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install -e 'packages/frameviz-py[dev]' build playwright websockets
node scripts/prepare_web_viewer_dist.mjs
pnpm --filter @frameviz/vue build
cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml
```

Windows 将 `.venv/bin/python` 替换为 `.venv/Scripts/python.exe`。运行隔离演示可使用 `.venv/bin/python tests/acceptance/demo.py`。若包含 Vue，先执行 `pnpm --filter @frameviz/vue exec vite build --config vite.acceptance.config.mjs`，再给演示传入 `--vue-dist packages/frameviz-vue/dist-acceptance`。Ctrl+C 结束。

源码开发也可用 `cargo run --manifest-path packages/frameviz-server/Cargo.toml -- 9527` 启动服务；服务绑定回环地址，需要匹配发现记录中的会话凭据。SDK 与运行时的区别见[安装说明](docs/INSTALLATION.md)。

## 兼容范围与限制

本分支的 0.7.0 使用 **0.7.0 协议**。请同步升级所有组件并重新编译 C++ 程序。目标平台为 Apple 芯片 Mac 和 Ubuntu 22.04／24.04 x86-64，Ubuntu 实体显卡验收仍待完成。

默认在本机开发。只向可信网络上的获准人员发放只读邀请。访客能收到隐藏对象和原始几何数据。Windows x64 桌面支持仍待真机验收。

[架构](docs/ARCHITECTURE.md) · [兼容性](docs/COMPATIBILITY.md) · [验证说明](docs/VALIDATION.md) · [发布检查](docs/RELEASING.md) · [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md)

版权 **qqfly**，采用 [MIT](LICENSE) 许可证。第三方署名与许可见 [NOTICE](NOTICE) 和 [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES)。

## Environment · 场景环境

`viz.set_environment("studio")` · `viz.set_ground(z=-0.78)` · [Python / C++ and migration / 迁移](docs/ENVIRONMENT.md)
