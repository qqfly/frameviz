# FrameViz

[English](README.md) · [官网](https://frameviz.qqfly.net/zh/) · [教程](https://frameviz.qqfly.net/zh/docs/) · [API 参考](https://frameviz.qqfly.net/zh/api/) · [示例源码](examples/README.md) · [更新日志](CHANGELOG.md)

用 **Python 或 C++** 画出三维数据，直接在图上调试。点一下点云里的异常点，就能查到它在 NumPy 数组里的行号。拖动轨迹终点，程序会重新计算整条曲线。C++ 程序运行时，还可以用 Python 连上它正在显示的场景，调整图中的对象。

不用安装，打开浏览器就能试试[点选点云](https://frameviz.qqfly.net/zh/docs/picking/#live)和[在两个视图里拖动轨迹终点](https://frameviz.qqfly.net/zh/docs/target_trajectory/#live)。

三维图可以显示在桌面窗口、浏览器或自己的 **Vue** 应用里。本地的 Rust Host 管理场景，Three.js Viewer 负责渲染。接口细节见 [API 约定](docs/API_Definition.md)。

**FrameViz 0.5.2 正式版** · [PyPI Python SDK](https://pypi.org/project/frameviz/0.5.2/) · [桌面运行时、C++ SDK 和示例下载](https://github.com/qqfly/frameviz/releases/tag/v0.5.2)

版权 **qqfly**，采用 [MIT](LICENSE) 许可证。第三方署名与许可见 [NOTICE](NOTICE) 和 [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES)。

## 在 macOS 和 Ubuntu 上快速开始

![左侧逐行输入 Python 命令，右侧的 FrameViz 场景随之更新](docs/media/python-terminal-and-view.webp)

用 `viz = fv.open()` 打开空场景，再逐行画出坐标系、点云和方块。[复制动图中的命令](packages/frameviz-py/README.md#start-in-python-or-ipython)。

在 Apple 芯片 Mac 或 x86-64 Ubuntu 22.04／24.04 上使用 Python 3.9 或更新版本。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install frameviz
.venv/bin/python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

`pip install frameviz` 已包含本机 Host 和浏览器 Viewer。`fv.open()` 优先使用发行版本相同的桌面 App，否则打开浏览器。无桌面 Ubuntu 会打印私有 Viewer 链接。安装完成后，浏览器方式可以离线启动。

如需原生窗口，可额外运行 `.venv/bin/python -m frameviz install-host`，然后重跑示例。需要下载时，命令会获取并校验配套 App。见[安装说明](docs/INSTALLATION.md#optional-desktop-app)。

在终端按 Ctrl+C 结束。接着可以运行 [Hello World](examples/python/01_basic_primitives/hello_world.py)，或查看[示例目录](examples/README.md)。Windows、C++ 和源码构建见[安装指引](docs/INSTALLATION.md)。

## 可以绘制什么？

![绘制对象及对应的 Python/C++ API](docs/media/drawables-overview.png)

| 数据或对象 | Python | C++ | 输入方式 |
|---|---|---|---|
| 坐标系 | `add_axes` | `addAxes` | 长度、半径、位姿 |
| 点云 | `add_points` | `addPoints` | N×3 坐标，可选 RGB 颜色 |
| 线段 | `add_lines` | `addLines` | 顶点，可选线段索引 |
| 盒、球、圆柱、圆锥、箭头、平面 | `add_box`、`add_sphere` 等 | `addBox`、`addSphere` 等 | 尺寸、位姿、颜色 |
| 索引网格 | `add_mesh` | `addMesh` | 顶点、三角形/多边形面，可选法线和逐顶点/逐面颜色 |
| 模型文件 | `load_mesh` | `loadMesh` | 服务提供的 STL / DAE URL |
| 重复图元 | `add_instances` | `addInstances` | 盒/球/坐标系，逐实例位置、四元数、缩放和 RGB |
| 三维标注 / 屏幕文字 | `add_text_3d` / `add_text_2d` | `addText3D` / `addText2D` | 文字、世界坐标 / 屏幕像素坐标 |

坐标与尺寸由你的应用提供；四元数按 **`[x, y, z, w]`** 排列。输入约定见 [API 文档](docs/API_Definition.md)，具体语言签名见 [Python](packages/frameviz-py/frameviz/viz.py) 与 [C++](packages/frameviz-cpp/include/frameviz/viz.hpp)。

## 使用 FrameViz

在 IPython 或 Python 会话中运行：

```python
import frameviz as fv
viz = fv.open()
viz.add_box()
```

Python 会复用兼容的运行环境，也能自动启动已安装的 macOS 或 Linux 运行时。Windows 从 Python 冷启动时，在当前 PowerShell 用 `FRAMEVIZ_TAURI_APP` 指定已安装的可执行文件。C++ SDK 可以自动发现已安装的 Windows App。独立 Python 脚本用 `viz.keep_running()` 保持运行，Ctrl+C 关闭视图和连接。`fv.open(window_mode=1)` 使用浏览器，`window_mode=0` 由应用管理页面。无 Linux 桌面时会自动打印私有链接。浏览器模式复用页面，各场景仍独立。需要同时保留多个页面时，使用 `reuse_browser=False`。

参见 [Python 分发说明](docs/PYTHON_DISTRIBUTION.md)、[macOS 打包](docs/MACOS.md)和[故障排查](docs/TROUBLESHOOTING.md)。

## 开发者功能案例

下面是实际 SDK → Host → Viewer 的短动图。采集时隐藏世界原点的辅助轴；主动绘制的 Axes 图元和交互需要的 Gizmo 手柄仍保留。基础场景使用合成数据；SO-101 使用有来源声明的外部模型与合成关节输入。动图不构成性能测试。[采集规范与源码对应](docs/media/README.md)。

### 颜色、透明度、显隐与位姿

创建对象后保存句柄，继续修改同一个对象：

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

```python
viz.set_pick_config(enabled=True, mode="object", button=0)
def picked(event):
    if event.get("handle"):
        viz.attach_gizmo(event["handle"], mask=0x07)  # 允许三个方向平移
viz.on_pick(picked)
viz.on_transform(lambda event: print(event))
viz.keep_running()
```

![真实鼠标拾取及 Gizmo 拖拽](docs/media/picking-gizmo.webp)

运行 [Gizmo 案例](examples/python/03_interaction/use_gizmo.py)或[物体与点云拾取案例](examples/python/03_interaction/use_picking.py)。

### 共享场景与独立相机

多个视图可以显示同一个场景，对象更新会同步到所有绑定的视图，各视图保留自己的相机。不同场景则拥有独立对象集合。

```python
second = fv.open(title="Top view", share_scene=viz.scene_id)
second.set_view_config(show_axes=False)
second.set_camera_view(eye=(0.01, 0, 8), target=(0, 0, 0.4), up=(0, 1, 0))
```

![透视与俯视窗口中的共享对象更新](docs/media/multi-view.webp)

对应示例：[多视图](examples/python/02_camera_views/use_multi_view.py)（加 `--independent` 对照场景隔离）、[相机控制与适配对象](examples/python/02_camera_views/use_camera_controls_fit_object.py)。

### 模型 URL 与文字标注

从服务提供的 URL 加载 **STL 或 DAE**。模型由浏览器加载，Python 所在机器上的任意文件路径并不是可用的模型 URL；跨域服务需要允许 Viewer 请求。三维标注随世界坐标定位，二维文字按屏幕像素定位。

```python
model = viz.load_mesh("http://127.0.0.1:8000/model.stl", color=(0.2, 0.55, 0.8))
label = viz.add_text_3d("Loaded STL", pos=(0, 0, 1.5), color="black")
viz.update_text_3d(label, text="Updated", pos=(0.5, 0, 1.5))
viz.add_text_2d("Status: ready", x=32, y=540, color="black")
```

![STL URL 加载、三维标注与屏幕文字](docs/media/labels-model.webp)

运行[模型与标注案例](examples/python/01_basic_primitives/use_load_mesh_and_labels.py)，默认加载内置四棱锥。[C++ 运行指令](examples/README.md#模型与文字)

### Vue 滑动条 → Python 后端 → 三维场景

将 Viewer 放到实际应用的控制面板旁。本案例直接复用[现有 Simple Slider 应用](examples/apps/simple_slider/README.md)：X/Y/Z 滑动条修改盒子位置，第四个滑动条控制旋转，“重置”恢复初始位姿。

```vue
<ControlPanel :box-handle="boxHandle" @update-transform="handleUpdateTransform" />
<FrameVizViewer name="simple_slider_viewer" :view-id="viewId" />
```

控制面板向经过认证的 Python 业务后端发送 `set_box_pose`，后端调用 `viz.set_transform(handle, pos=..., quat=...)`，Viewer 显示 Host 更新后的场景。Host 与业务通道使用独立凭据，由启动流程在运行时提供。

![Vue 滑动条通过 Python 后端控制对象位移和旋转](docs/media/vue-sliders.webp)

准备好源码依赖、Python SDK 和匹配的 App/Host 后：

```sh
python -m pip install -r examples/apps/simple_slider/python/requirements.txt
pnpm --filter simple-slider-app build
python examples/apps/simple_slider/python/run_browser_demo.py
```

启动器会打开带有临时凭据的本地页面；在启动终端按 Enter 结束本次演示。参见[启动说明与交互链路](examples/apps/simple_slider/README.md)、[控制面板](examples/apps/simple_slider/src/components/ControlPanel.vue)、[Python 后端](examples/apps/simple_slider/python/backend_simple_slider.py)和 [Vue SDK](packages/frameviz-vue/README.md)。[最小组件接入示例](examples/vue/README.md)仍保留，便于初次嵌入。机器人关节应用是另一类接入示例，其当前公开模型为占位几何，并非真实物理机器人模型。


### SO-101 机械臂模型与关节控件

用同一套 Viewer 和对象位姿 API 显示真实机械臂模型。本动图展示通过 Vue 控件操作 **SO-101 的五个手臂关节和夹爪**，最后恢复初始姿态。SO-101 是 [LeRobot 官方支持的平台](https://huggingface.co/docs/lerobot/so101)。

![FrameViz 中的 SO-101 关节滑条与夹爪控制](docs/media/so101-joint-controls.webp)

模型来自 [MuJoCo Menagerie SO-101](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/robotstudio_so101)，固定版本 `98a70c569c4c1b6da467a20012f766ee1f8dc521`，采用 [Apache-2.0 许可](docs/media/LICENSE-so101-model.txt)。[Python 示例](examples/python/04_robotics/extra/README.md) 首次运行时将固定版本的模型下载到本地缓存。仓库收录示例代码、演示 WebP 和来源声明。

动图运行 [SO-101 教学案例](examples/python/04_robotics/extra/README.md)，使用 FrameViz 原生关节控件。

## C++ 与更多案例

C++ SDK 使用同一 Host、协议和对象句柄，API 采用 `addMesh`、`updateInstances`、`setCameraView`、`attachGizmo` 等驼峰命名。下载 [Apple 芯片 SDK](https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-cpp-sdk-macos-arm64.tar.gz)或 [Ubuntu x86-64 SDK](https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-cpp-sdk-linux-x86_64.tar.gz)，按 [CMake 安装说明](docs/INSTALLATION.md#c-sdk)接入。两种语言共用一个[示例 ZIP](https://github.com/qqfly/frameviz/releases/download/v0.5.2/FrameViz-0.5.2-examples.zip)。

应用场景还包括[合成机械臂](examples/python/04_robotics/use_robot_arm.py)、[占据格实例](examples/python/01_basic_primitives/use_instancing.py)和[独立应用](examples/apps/README.md)。

### 开发者教程

- [拖动目标和轨迹](examples/python/03_interaction/use_target_trajectory.py)。用 Gizmo 事件更新应用计算的轨迹。

[Python／C++ 案例清单](examples/INVENTORY.md)也提供场景树、控件、PNG 和离线 HTML 的运行入口。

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

FrameViz 0.5.2 使用 **0.5.0 协议**。请使用同一发行版本的 App 与 SDK。Apple 芯片 Mac 和 Ubuntu 22.04／24.04 x86-64 提供 Python wheel 和 C++ SDK。Ubuntu 已验证浏览器及容器桌面流程，实体机显卡与原生窗口交互待验收。

FrameViz 面向本地单用户使用。

[架构](docs/ARCHITECTURE.md) · [兼容性](docs/COMPATIBILITY.md) · [验证说明](docs/VALIDATION.md) · [发布检查](docs/RELEASING.md) · [贡献指南](CONTRIBUTING.md) · [安全反馈](SECURITY.md)
