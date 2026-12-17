# FrameViz 0.6 · 场景树、控件与显示输出

本页说明节点、相机、控件和输出的行为。使用配套的 Host、Viewer 和 SDK。参见[从 0.5 升级](COMPATIBILITY.md#upgrading-to-06)和[运行中场景的检查方法](INSPECT.md)。

## 3 通用场景树与独立 Camera View

- ID 在 Host 会话内唯一。节点有可选父节点、可重复名称和 JSON 对象标记。默认名称为空字符串、标记为空对象。名称最多 1024 UTF-8 字节，标记序列化后最多 16 KiB。
- 位姿由平移与旋转组成。输入可用 `{"position":[x,y,z],"quaternion":[qx,qy,qz,qw]}` 或七元素 `[x,y,z,qx,qy,qz,qw]`。四元数固定为 xyzw，有限且非零的四元数归一化。局部位姿默认为零平移和单位四元数。查询可附带列主序刚体 4×4 矩阵。输入采用已有字段 `pos`、`quat` 时保持兼容，并禁止同时提交互相冲突的别名。
- 图元尺寸、模型单位换算、每个实例的尺寸与对象几何缩放仍可设置。几何缩放作用在节点坐标系内的几何上，子节点只继承父节点刚体位姿。既有 `scale` 尺寸参数映射到对象几何缩放。新接口用 `geometry_scale` 表达这一含义，位姿数据和几何缩放分字段管理。
- `add_node` 创建空节点，创建场景对象时可给父节点、名字与标记。 `set_parent(handle, parent, local_transform=...)` 的默认行为是保持对象及子树的世界位姿。显式传入 `local_transform` 时采用新父节点下的给定局部位姿。`parent=None` 将对象移到根，采用相同规则。原子验证父节点存在、属于同一场景且不会成环，然后一起提交关系与位姿。
- `set_object_metadata` 只修改指定字段，`list_objects` 返回可重建树的平铺记录。 `get_transform` 默认局部，也可查询世界。拖动事件含已提交的局部和世界位姿。点选事件含对象 ID、祖先链、名称和标记，元数据由 Host 根据当前对象树生成。
- 父节点隐藏时保留子节点的自身开关。删除整个子树并释放挂接的 Gizmo 和失去引用的资源。异步模型先创建刚体节点，资源未就绪也能挂子节点，删除后迟到结果不能复活对象。
- 大点云公开为一个点云 ID。内部块为几何数据，统一移动、显示、删除和拾取。`update_points` 可以保留句柄并替换整批数据。点选的全局索引从零开始，属于命中时的 `data_seq`。读取原始点之前先核对句柄和批次。新连接无需拥有最初上传点云的 SDK 实例即可操作同一 ID。
- 每个 View 独立拥有 Camera View，包含观看位置、方向和投影设置。独立视图可以观察同一场景。相机或传感器模型仍按普通场景对象管理。新视图、刷新和重连恢复场景树和该 View 的 Camera View。
- 相机可挂在当前场景的节点上。使用 `set_camera_view(reference_frame=handle, position=..., quaternion=...)` 指定相对安装位姿，四元数为 `xyzw`，局部 `-Z` 朝前、`+Y` 朝上。挂载期间相机导航锁定，仍可点选和拖动场景对象。再次修改位姿必须显式传参考帧。传 `reference_frame=None` 和世界位姿可解除挂载。删除参考节点或其祖先、清空或切换场景时保留最后的世界视角。
- 验收覆盖旋转父节点改挂与解除、显式局部位姿、拒绝原子性、几何缩放隔离、真实拖动/点选、跨块索引、异步加载、双视图和 C++ 安装消费。记录一千节点的帧率与更新延迟。

## 4 七种小控件

- Host 拥有场景级定义和值。清空绘图时保留控件，销毁场景时回收控件。控件类型是 number、checkbox、select、text_input、button、text、group。值与范围在 Host 校验。界面按纯文本渲染标签。嵌入 Vue 时面板默认隐藏，仍可查询和修改控件。
- 带范围数值同时显示滑条和精确数字输入。由应用选择 `update_mode="continuous"` 或 `"commit"`。前者可合并未执行的中间拖动值，必须保留每次结束值和离散事件。后者仅在松手或精确输入提交时执行一次。键盘调整也可提交。
- 用户提交更新 Host 和各 View，事件携带场景、视图、控件 ID、值、来源、阶段及 revision。来源为 `user` 或 `program`，阶段为 `input` 或 `commit`。程序写值默认只同步显示，`emit=True` 时触发一次事件。按钮一次点击对应一次离散事件。
- 同一客户端对同一控件重复调用 `on_widget_change(id, handler)` 时替换原有处理逻辑。 `append=True` 显式追加，按注册顺序调用。应用自有控件通过读写和事件接口联动。
- 验收包含两种真实拖动模式、数字输入、重绑定与追加的次数、多视图同步、静默重置、显式事件和 Vue 面板开关。

运行 [滑条和重置示例](../examples/python/03_interaction/use_scene_slider.py)。

```bash
python examples/python/03_interaction/use_scene_slider.py --mode continuous
python examples/python/03_interaction/use_scene_slider.py --mode commit
```

拖动滑条可调整立方体的位置。数字输入框支持直接键入精确值并按 Enter 提交。
程序可用 `get_widget_value(id)` 读取，调用 `set_widget_value(id, value)` 更新所有视图。
要在程序赋值时执行已注册处理逻辑，传入 `emit=True`。

## 6 显示状态查询、截图与教程 HTML 导出

- `set_camera_view(eye=..., target=..., up=..., fov=...)` 设置世界视角。默认的 `up` 是 `(0, 0, 1)`，视线与其共线时请显式指定 `up`。垂直 FOV 支持 10 至 120 度（含端点）。FOV 通过 `set_camera_view()` 设置。
- `get_camera_view()` 返回世界 `eye`、`target`、`up`、`projection` 和 `clipping`。`get_camera_view(frame="reference")` 返回 `position`、`quaternion`、`reference_frame` 和同样的投影、裁剪参数。查询结果可传给 `set_camera_view(**state)`、`fv.open(camera_view=state)` 和 `screenshot(camera_view=state)`。对已挂载相机用世界结果恢复时，显式添加 `reference_frame=None`。C++ 使用 `getCameraView(CameraFrame::Reference)` 和 `setCameraView(CameraViewOptions::fromSnapshot(state))`。
- `projection=fv.Pinhole(fx=..., fy=..., cx=..., cy=..., image_size=(width, height))` 使用标定内参。镜头已校正时可直接使用针孔。原始图像可额外指定 `distortion=(k1,k2,p1,p2,k3)`，系数需通过有效画面的可逆性校验。标定视图等比缩放，多出的区域留边。`projection=fv.Orthographic(ortho_height=...)` 使用场景单位定义正交高度。三种投影都支持 `clipping=(near, far)` 或 `clipping="auto"`。
- `fv.open()` 可在首帧前应用 `camera_view`、`camera_controls` 和 `view_config`。C++ 对应 `InitialViewOptions`。新相机配置需要配套的 Host 和 Viewer。
- `get_display_state()` 返回当前 View 和场景的显示记录。对象以父节点在前的顺序返回，带局部和世界位姿。使用 `get_display_state(include_bounds=True)` 请求 Host 可计算的世界轴对齐包围盒，或用 `print(viz.describe_scene())` 查看文字摘要。Host 缺少几何信息时会标明包围盒未采集。对外部模型，另用 `get_model_status([handle])` 在原交互页面查询加载结果和可用的世界包围盒。浏览器操作更新所属 View 的 Camera View，供再次连接和脚本查询。
- 查询提供显示对象及层级、刚体位姿、可见性、颜色、几何属性、元数据和每个 View 的 Camera View。文字摘要包含有数据支撑的世界包围盒，缺失时明确标注。场景同步继续服务新连接、刷新和恢复。
- `viz.screenshot(path=None, *, camera_view=None, width=None, height=None)` 默认使用此 View 的观看参数，支持另给临时 Camera View。返回 PNG 字节，给路径时同时保存。后台渲染器独立于已打开的 Viewer。截图使用指定 View 的渲染模式（例如线框），不改变任何窗口尺寸或相机。无窗口时自动准备后台渲染环境，连续请求可复用。后台组件需要额外安装时提供一次性安装流程。
- 默认截图和显式挂载相机从同一份场景快照取相机与对象。显式世界视角固定相机位置。截图等待快照需要的缓冲和引用资源；失败时报告具体资源或渲染错误。教程 HTML 以导出时的世界视角作为初始视角。
- `viz.export_html(path, *, animation=None)` 导出自包含页面。独立打开和教程嵌入均可用，浏览器可旋转、缩放。可选动画为上层给定的时间和对象刚体位姿，提供播放、暂停、进度调整；观看相机独立于动画。验证断网、几何与资源完整、真实交互和文本安全转义。
- 应用或 robotics runtime 管理业务状态和项目重建。通用场景文件格式及公开文件保存、加载、导入暂缓。教程 HTML 直接使用显示数据。交互式规划和求解由教程的上层程序提供。

### PNG 截图

[完整脚本](../examples/python/06_scene_output/save_png.py)演示从临时视角生成 PNG。

先在使用 FrameViz 的 Python 环境安装同版本 SDK 的 `capture` extra 和后台浏览器。
从源码开发时运行以下命令。

```bash
python -m pip install -e 'packages/frameviz-py[capture]'
python -m playwright install chromium
```

```python
import frameviz as fv

viz = fv.open(window_mode=0)
viz.add_box(color="#157db5")
png = viz.screenshot("scene.png", width=720, height=480)
viz.close()
```

也可传入 `camera_view=viz.get_camera_view()` 的同结构数据，改变这一次的拍摄视角。
后台 Chromium 自动启动并在同一个 Python 进程中复用。默认使用同版本本机 Host 提供的 Viewer。
在 C++ 中调用 `viz->screenshot(path, cameraView, width, height)`。C++ 每次调用启动同一个可选渲染器的独立进程，使用 `FRAMEVIZ_PYTHON` 指定上述环境。[C++ PNG 案例](../examples/cpp/06_scene_output/save_png/main.cpp)

### 离线教程

[完整脚本](../examples/python/06_scene_output/export_html.py)演示导出带位姿动画的 HTML。

使用和截图相同的后台组件。仅导出静态场景时调用 `viz.export_html("lesson.html")`。
也可以给对象 ID 指定预先计算好的局部刚体位姿轨迹，时间单位为秒，严格递增。

```python
box = viz.add_box()
viz.export_html("lesson.html", animation={
    box: [
        {"time": 0, "pose": [0, 0, 0, 0, 0, 0, 1]},
        {"time": 2, "pose": [1, 0, 0, 0, 0, 1, 0]},
    ],
})
```

读者双击 `lesson.html` 即可浏览，或由教程页面以 `<iframe src="lesson.html" title="位姿动画"></iframe>` 嵌入。
播放、暂停、进度和 Loop 只作用于预计算轨迹，读者仍可独立旋转和缩放视角。使用新版 Viewer 重新导出 HTML 后可用 Loop。
导出时需要能加载场景引用的模型和图片，成功后页面携带其绘图数据。
在 C++ 中调用 `viz->exportHtml(path, animation)`，动画 JSON 使用相同的字段。[C++ HTML 案例](../examples/cpp/06_scene_output/export_html/main.cpp)

### C++ 场景节点

```cpp
frameviz::SceneNodeOptions joint;
joint.pose = frameviz::RigidPose::fromArray({0, 0, 0.1f, 0, 0, 0, 1});
joint.name = "shoulder";
auto parent = viz->addNode(joint);

frameviz::SceneNodeOptions link;
link.parent = parent;
link.pose = frameviz::RigidPose{{0.4f, 0, 0}};
auto box = viz->addBox({0.8f, 0.1f, 0.1f}, {}, {0, 0, 0, 1}, {1, 0, 0}, link);
auto world = viz->getTransform(box, frameviz::TransformSpace::World);
viz->setParent(box, std::nullopt);
```

旧绘图参数仍可直接使用。提供 `SceneNodeOptions::pose` 时，以它为准。
`loadMesh` 的 `scale` 和 `SceneNodeOptions::geometryScale` 都作用于对象自身。
`getTransformMatrix` 返回列主序的刚体矩阵。


### 接入正在运行的应用

```python
import frameviz as fv

viz = fv.connect(view_id="v_1")
hosts = fv.list_hosts()
other = fv.connect(url=hosts[-1]["ws_url"], view_id="v_1")
```

`list_hosts()` 返回当前本地状态目录中能认证的兼容 Host，按启动时间排序。
应用已有多个 View 时指定 View ID。显式提供 URL 时直接选择对应的 Host，
SDK 从本地状态目录取得凭据。

### 嵌入当前 View 并监听连接状态

```python
import frameviz as fv

viz = fv.open(window_mode=0)
viz.add_box()
unsubscribe = viz.on_viewer_status(lambda event: print("Viewer ready:", event["ready"]))
print("Initial state:", viz.is_viewer_ready())
viewer_url = viz.get_viewer_url()
```

可把 `viewer_url` 设为本机应用里 iframe 的 `src`，也可从浏览器打开。地址使用当前已认证的 Host、View ID 和会话凭据，无需读取 discovery 文件。凭据放在 URL 片段中，只应交给可信的本机界面。向其他设备共享时使用下节的只读链接。

第一个 Viewer 认证成功且 Host 将初始场景加入其发送队列后，回调收到 `{"view_id": ..., "scene_id": ..., "ready": True}`。最后一个可用 Viewer 离开时收到 `ready=False`，包括发送队列积压导致断开的情况。多个 Viewer 同时观看时，单个 Viewer 的刷新通常不会改变可用状态。场景保存在运行中的 Host，重连使用同一 View。回调反映连接状态，模型与材质可能仍在加载。订阅只接收注册后 SDK 收到的事件。注册后可调用 `is_viewer_ready()` 读取当前状态，结束监听时调用 `unsubscribe()`。

状态通知需要支持 `viewer_status` 事件的新版 Host。旧 Host 可用 `is_viewer_ready()` 查询。C++ 可用 `onEvent("viewer_status", handler)` 并按 `viewId()` 过滤事件。


### 在局域网分享只读视图

在需要共享时，用本机实际的局域网地址启动独立 Host。例如：

```sh
frameviz-server --lan-address 192.168.1.20
```

本机 SDK 仍连接环回地址。打开或接入场景后，调用 `viz.get_lan_view_link()`
生成绑定到当前视图和场景的链接。读者可以旋转和缩放自己的视角，程序的场景
更新会同步显示。结束视图或将它切换到其他场景会撤销链接。
只有使用启动参数时才开启局域网监听。链接使用本地网络的 HTTP 与 WebSocket，
适用于可信局域网。场景中使用外部模型时，其资源地址需能由读者访问。
