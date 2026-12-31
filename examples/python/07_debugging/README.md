# 三维算法调试

前三个实验使用合成数据。请使用与本分支协议匹配的 SDK 和 Host，无需下载模型或安装仿真器。两种语言打开的场景相同，可以任选一种启动。Python 的检查脚本能接入两者。

## 从哪里开始

在仓库或本次示例包的根目录运行，使用已安装 FrameViz 的 Python 环境。程序优先使用同版桌面 App。Python 回到终端按 Ctrl+C 退出，C++ 按 Enter 或 Ctrl+C。仅关闭浏览器标签页不会结束程序。

```sh
python3 examples/python/07_debugging/use_coordinate_mismatch.py
```

已安装配套 C++ SDK 的用户可以改用以下命令。自定义安装前缀见 [C++ 编译说明](../../cpp/README.md)。从完整源码构建时也可以直接使用仓库中的 SDK。

```sh
cmake -S examples/cpp -B .cache/debug-examples -DCMAKE_BUILD_TYPE=Release
cmake --build .cache/debug-examples --config Release --target coordinate_mismatch collision_geometry trajectory_error
.cache/debug-examples/bin/07_debugging/coordinate_mismatch
```

## 同一块桌面，为什么一侧漏检？

灰色是世界系中的桌面。红箭头指向一个已知落在桌板内部的检测点。蓝、橙两个轮廓分别来自左、右基座下实际用于检测的桌面输入。为便于看清重合的边，轮廓略高于桌面。测量使用原始位姿。两个简化的机械臂只标识基座，计算内容为点是否落在盒内。

1. 保持 **Convert from world** 为 **Neither**。先判断哪一路输入有问题。两边对同一点应该都报告 HIT。
2. 保留原程序，在第二个终端用下方命令读取一次场景。将 `v_1` 换成第一个终端显示的 View ID。脚本会退出，原窗口继续运行。
3. 在窗口中分别选 Left 和 Right。每次都从原始数值出发，只将选中的一路按世界位姿转到对应基座系。观察检测结果，再次运行检查脚本，确认误差是否消失。选 Neither 可恢复原始故障。

```sh
python3 examples/python/07_debugging/inspect_coordinates.py v_1
```

也可以在 IPython 逐行检查。请在同一台电脑、同一个 Host 下操作。

```python
import frameviz as fv
viz = fv.connect(view_id="v_1")
state = viz.get_display_state()
tables = {o["tags"]["source"]: o for o in state["objects"]
          if o["tags"].get("case") == "coordinate_mismatch"}
print(tables["Right"]["local_transform"])
print(tables["Right"]["world_transform"])
print(tables["world"]["world_transform"])
```

想验证自己的判断，可以临时画一根箭头，从错位的桌面中心指向实际中心。两点重合时跳过这一步。添加的对象会出现在共享场景，结束时只删除自己创建的箭头。

```python
a = tables["Right"]["world_transform"]["position"]
b = tables["world"]["world_transform"]["position"]
import math
if math.dist(a, b) > 1e-4:
    arrow = viz.add_arrow(start=a, end=b, radius=0.012, color="red")
    try:
        input("观察红色箭头，按 Enter 移除")
    finally:
        viz.remove(arrow)
```

要让原程序重算，通过它注册的控件回调提交选择。等待面板刷新后重新查询。直接修改显示对象的位姿不会修改应用的输入。

```python
choice = next(w for w in state["widgets"] if w["label"] == "Convert from world")
viz.set_widget_value(choice["id"], "Right", emit=True)
# 在下一行重新读取，前面保存的 state 仍是原来的快照。
print(viz.describe_scene())
viz.close()
```

<details>
<summary>对照结果与检查方法</summary>

右侧漏做了坐标变换。入口数据以米为单位，只有绕 Z 轴的旋转，四元数采用 xyzw。检查脚本从同一份场景快照取得世界位姿，比较原点距离及相对旋转角。它不会从原始常量重新推算出正确的输入。

| 额外转换哪一路 | 左侧偏差 | 右侧偏差 | 左 / 右检测 |
| --- | --- | --- | --- |
| Neither | 0 | 1035.89 mm、35° | HIT / MISS |
| Left | 1001.05 mm、25° | 1035.89 mm、35° | MISS / MISS |
| Right | 0 | 0 | HIT / HIT |

把这个方法用到真实工程时，记录送入算法的那一份局部位姿，在基座下显示它。若使用 `set_parent`，显式传入 `local_transform`。默认改挂会保持世界位姿，可能把错误掩盖掉。

</details>

## 为什么看着能放进去，却报告碰撞？

```sh
python3 examples/python/07_debugging/use_collision_geometry.py
# 或
.cache/debug-examples/bin/07_debugging/collision_geometry
```

蓝色盒子组成篮子，橙色盒子代表把提手下方开口填满的粗略碰撞模型。用 Sample ID 选一个球心，红球表示被拒绝，绿球表示通过。切换 **Fill opening** 前先预测哪个结果会改变。

- 103 始终可行。18 仅被橙色盒子挡住。72 始终碰到右侧篮壁。
- 勾选 **Pick points only** 暂时隐藏会遮挡鼠标的几何，再左键点一个深色点。篮子自动恢复。点云中的索引 0、1、2 对应原始编号 103、18、72。若刷新旧版 Viewer 后未响应，重新勾选一次。
- 判定只检查给定位置的球与盒是否接触，不验证整条运动路径。替换真实数据时保留候选原始编号、拒绝原因和引擎实际使用的几何。

## 哪个采样时刻偏差最大？

```sh
python3 examples/python/07_debugging/use_trajectory_error.py
# 或
.cache/debug-examples/bin/07_debugging/trajectory_error
```

蓝色为规划，橙色为合成的测量轨迹。拖动 Sample 时，两枚标记跟随同一采样时刻，红线连接两点，带符号的高度误差为测量值减规划值。直接输入小数会按最近的采样点显示，半整数向上取整。第 0 和 80 点误差为零；第 20 点约 +50.6 mm，第 40 点（0.50 s）达到 +160.0 mm。替换自己的轨迹前，先统一坐标系、单位和时间戳。

三个入口都支持 `--no-window`，供已准备好独立 Viewer 的嵌入场景和自动测试使用。

## 测量恢复后，怎样保留上一次失败？

```sh
python3 examples/python/07_debugging/retain_failure.py
```

主程序按顺序画出 41、42 和 43 号测量。第 42 帧超差，应用在恢复前把当时用于判定的工位、传感器和标记位置画进独立 Scene。蓝球表示参考点，橙色方块表示读数。程序保留两个 View，终端分别打印已恢复和被拒绝的 View ID。无界面时加 `--no-window`。用第二个终端接入被拒绝的 View，替换下方示例 ID。

```python
from contextlib import closing
import frameviz as fv

with closing(fv.connect(view_id="v_2")) as v:
    state = v.get_display_state()
    for station in v.filter_objects(tags={"role": "station"}, state=state):
        root = station["handle"]
        for row in v.filter_objects(root=root, tags={"role": "reading"}, state=state):
            print(station["name"], row["tags"]["index"],
                  v.relative_pose(row["handle"], root, state=state)["position"])
```

只读查询由示例代码自律。授权客户端仍可写入场景。蓝球和橙色方块分别挂在工位和传感器下，比较前须转换到同一工位坐标系。关闭观察连接后，原程序仍可继续。

应用持有不可变的输入数据。每次保留都会重绘必要几何，句柄重新分配。成功后再关闭上一份，重绘中最多同时存在三个 Scene。失败会清理候选并向调用方抛出异常。不同 Scene 共享 Host 资源额度，大点云需要另外评估上传和内存成本。Ctrl+C 关闭本程序，Host 退出后不保留现场。
