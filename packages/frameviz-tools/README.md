# FrameViz Tools · 0.7.0 开发预览

[安装同批成品 / Install the matching kit](../../docs/INSTALLATION.md) · [先读一帧 / Inspect one sample](../../examples/tools/README.md)

已连接表示通信建立。模型仍可处于同步中。实线是最后成功提交的样本，虚线表示预览或请求。刷新会暂停。回调失败时部分对象可能已更新，核对错误和实际位姿后再主动重试。

A connection can precede mesh loading. The solid line tracks the last successful sample. Dashes show a preview or request. A callback can write part of a scene before failing. Check the error and actual poses before retrying. Reload pauses playback.

[五组离线与两组可选双语言示例](../../examples/tools/README.md)使用 0.7.0 SDK 与兼容的本机 Host。用户程序只需自己的数组和浏览器，无需 ROS、Robotics Runtime、前端开发工具或 GPU 计算库。Tools 持有 Manual View，用公开 SDK URL 嵌入标准 Viewer。单文件网页不依赖外部资源。

## 安装与构建

0.7.0 的 Python 主包和完整 C++ SDK 均包含 Tools。日常绘图只需 `import frameviz as fv`。要用工具时再写 `from frameviz import tools as ft`。本地候选在新环境中从已核验的 wheel 目录安装 `frameviz==0.7.0`，公开发行后只需 `pip install frameviz`。不需要 ROS 或独立机器人运行时。

From 0.7.0, one install includes all three tools. [Use the private kit](../../docs/CANDIDATE.md) until release. The wheel includes a self-contained Timeline page. Building C++ from source reads that same file at configure time. The installed SDK works without Python.

```cmake
find_package(frameviz CONFIG REQUIRED COMPONENTS timeline urdf)
target_link_libraries(app PRIVATE frameviz::timeline frameviz::urdf)
```

## 回放

```python
from frameviz import tools as ft

tl = ft.Timeline(t)
tl.points("球心", center, trail=True)
tl.curve("高度", height, unit="m")
tl.show()
```

- 严格递增、有限秒值，允许负值、单样本与不均匀间隔。数组注册时复制。先注册所有对象与回调，再定位与 show。单点形状 N×3，定长组 N×K×3 仅移动标记。单点 trail=True 或 Trail::On 显示采样点、整条路径和活动球，关闭仅显示活动球。三维视图用于观察，可自行设置 SDK 拾取和用户监听。Timeline 仅根据曲线、事件、序号、单步和程序调用定位。输入序号后按 Enter，失焦放弃草稿。
- curve 接受 N 或 N×K，labels 为各列名，每次调用单独一行。NaN 断开，无穷报错。event(label, index=i) 与 seek(index=i) 使用零基索引。seek(time=s) 取最近，平分取早。先匹配精确端点，再比较相邻秒数各除二后的和，不对近邻增加容差。C++ 用 event(label,i)、seek(i) 和 seekTime(s)。step(±1) 到边界停止，play(rate) 以正倍率按原始时间播放，选不晚于播放时钟的最后一个样本，播放中调速从切换时的连续进度衔接。pause() 暂停，再播放从当前成功样本起算。
- @tl.on_frame 和 tl.onFrame(fn) 在调用线程串行接收实际应用的原始索引，禁止递归 seek。首次应用开始即冻结轨迹、事件、曲线、树和回调注册，即使首帧失败也一样。一次拖动中连续相同目标合并，失败即终止本次手势，新动作可重试。单步等候已提交的定位，前序失败时取消依赖步，自动回放期间排入的单步也遵守这一规则。刷新后先等待成功索引。按住方向键或在步进按钮上按住 Enter 可连续浏览。发生失败、失焦或另行定位后，请松开再按。单步按钮在按下鼠标或空格时记录当前状态，若释放前发生失败，松开不会自动重试。看到失败后可以重新定位，已有成功索引时也可主动单步。异常时暂停，场景可能部分更新。show() 阻塞，在主线程一次运行一个实例，结束后 close() 可重复调用。C++ 暂时接管 SIGINT。不要在其他线程中调用 SDK 或改变记录。
- [本机通信与交互](web/README.md)。只使用本机可信浏览器和本地可信输入。不要把个人 Viewer 地址交给其他页面或写入日志。

## 关节或外部位姿

```python
arm = ft.urdf(viz, "two_link.urdf")
arm.set_joints([0., 0.], names=["shoulder", "elbow"])
viz.add_axes(parent=arm.links["tool0"], length=.08, radius=.002)
```

可信本地单根树支持 fixed、continuous、revolute、prismatic，原点乘运动，visual 偏置只作用于几何。相对路径从描述文件所在目录起算。显式映射用 `ft.urdf(viz, path, packages={"arm": folder})` 或 `ft::urdf(viz,path,{{"arm",folder}})`，package://arm/... 限映射根内且大小写一致。STL、DAE 仍受 SDK 限制，不执行宏。无 visual 才显示骨架。

行内 RGBA 优先于顶层命名色。无色 DAE 交给 SDK，保留分区。无色基本体和 STL 使用 RGB (0.68,0.72,0.76)。需要旧蓝色可在 visual 内写 `<material name="blue"><color rgba="0.38 0.62 0.78 1"/></material>`。未解析名字或 URDF texture 会提示降级。SDK 写入及异步解码不提供跨对象回滚。

names 只含独立活动关节。标准 mimic 取 multiplier × source + offset，默认 1、0，支持同单位依赖链。首次构造为参考零位，实际输入超限会告警并保留值。单关节单执行器 SimpleTransmission 只作说明，始终输入 rad/m，不做减速换算。忽略惯量、碰撞、控制元数据，不求解动力学。插件从动、未知传动、闭链和命名空间元素不支持，请单独建骨架并输入外部 FK。

**Local URDF.** Map package names to trusted local directories explicitly. Named colours may follow their uses. Inline RGBA wins. Uncoloured DAE keeps file materials, while STL and primitives use neutral RGB. Supply independent joints in radians or metres. Linear mimic follows its source. SimpleTransmission never rescales joint data. Use Skeleton with external FK for coupled mechanisms.

```python
import numpy as np
arm = ft.skeleton(viz, [("elbow", "end"), ("base", "elbow")])
world = {k: np.eye(4) for k in arm.links}
world["elbow"][0, 3] = .4
world["end"][0, 3] = .7
arm.set_poses(world, space="world")
```

```cpp
#include <frameviz/tools/skeleton.hpp>
void preview(frameviz::Viz& viz) {
    auto arm = frameviz::tools::skeleton(viz, {{"elbow","end"},{"base","elbow"}});
    frameviz::tools::Poses world{{"base",{}},{"elbow",{{.4f,0,0}}},{"end",{{.7f,0,0}}}};
    arm.setPoses(world, frameviz::TransformSpace::World);
}
```

world 把节点坐标变到世界，local 变到父帧，根的局部量即世界量。所有节点都必须给出，父子同时刻换算为 inv(parent) × child，不能缺运动父帧。Python 输入刚体 4×4，C++ 为 RigidPose（位置和 xyzw 四元数）。非单位基座可直接设置根句柄，关节回放保留基座。固定附件用 SDK parent 单独挂载。

回放时用 tl.viz 或 tl.viz() 创建树，选择 tl.joints(arm, q, names=names) 或 tl.poses(arm, frames, space="world")。C++ 使用 tl.joints(arm, q, names) 或 tl.poses(arm, frames, frameviz::TransformSpace::World)。frames 每帧为一份按名称索引的完整位姿表。每棵树一个变换批次，绑定后禁止工具二次驱动。普通 SDK 仍可以直接修改句柄，请勿再绑定 Gizmo 或其他写入者。姿态在内存中预计算，适合有限长度记录。

### 读图与依赖范围

按注册顺序给轨迹与活动标记分色，七色循环。名称、编号和最后成功样本的 z 值可用于核对上下关系。活动球半径取最大轴行程的 2%，限制在 2 到 22 mm，静止点取 10 mm。竖向滚动可查看多行，Shift 加滚轮在指针处缩放。时间偏置很大时，横轴以记录起点为零，Δ 显示与该起点的时间差。下方的起点和当前绝对秒数可以选中复制，缩放或单步不会改变基准。普通记录中若相邻时刻需要较长的小数才能分辨，页面也会预留完整秒值的位置。

构建全部 Tools 时需要 LibXml2。Timeline 的 HTTP 头来自 examples/apps/urdf_robot/cpp/include/httplib.h，JSON 头由基础 SDK 提供。安装后只需对应静态库和 SDK，许可见 share/frameviz/TOOLS-NOTICE.txt 和 licenses。macOS 在 URDF 链接时使用系统 xml2。其他平台默认查找 LibXml2。仅用骨架或 Timeline 可显式指定 COMPONENTS skeleton 或 COMPONENTS timeline，跳过 XML 查找。基础 SDK 消费者不查找 Tools。Python wheel 附项目 MIT 许可。

[从外部 FK 到静态和逐帧显示](../../examples/tools/README.md)。arm.preview 为真表示骨架预览。主动关节列表 arm.names 按文件顺序，更新时按传入的 names 对应各列。引用错误不会改用骨架。SDK 接受网格后仍可能发生异步解码失败，需检查 Viewer 加载状态。

## Installed API / 实装接口

[Start with a plot](../../examples/tools/README.md). Use `from frameviz import tools as ft`. Timeline takes N increasing seconds, points take N×3 metres and curves take N or N×D values with unit and labels. Configure before first application. on_frame / onFrame runs on the main thread. Preserve the last successful index, check partial SDK writes on failure and explicitly seek to retry. Use an event, chart or index for selection. Automatic 3D lookup is deferred.

skeleton builds a named tree from directed parent-child edges. Supply every node, including the root, in local or world space. urdf resolves local files relative to the model and explicit package mappings. Use radians and metres in named joint columns. Unsupported couplings need external forward kinematics. See [world poses](../../examples/tools/README.md).

C++ headers live in `<frameviz/tools/...>` under `frameviz::tools`. Select `timeline`, `skeleton` or `urdf` with COMPONENTS and link the matching `frameviz::` target. Plain `find_package(frameviz CONFIG REQUIRED)` only loads the core. XML is needed to build the full SDK and to link URDF. On Ubuntu install `libxml2-dev` for URDF. Source builds can use `-DFRAMEVIZ_BUILD_TOOLS=OFF` for a core-only project.
