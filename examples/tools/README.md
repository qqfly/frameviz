# FrameViz Tools · 从数组到交互回放

先运行 timeline_points，点击下方曲线最高处，查看 #50 和三维球心。上方只用于观察和转动相机。输入序号后按 Enter 确认，Esc 或移开焦点会丢弃草稿。

本地预览配套 FrameViz 0.7.0。一次安装即可使用基础绘图和全部工具。已有本批环境时直接运行脚本。以下命令在解压后的 examples/tools 下执行，先把 WHEELS 和 SDK 设为本机下载目录（完整 dist 用其下的 wheelhouse） 与解压后 C++ SDK 的绝对路径。Mac arm64 离线包配 Python 3.14。安装和编译可断网，显示需要本机浏览器和回环连接。

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links "$WHEELS" frameviz==0.7.0
.venv/bin/python python/timeline_points.py
```

```bash
cmake -S cpp -B build -DCMAKE_PREFIX_PATH="$SDK" -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
export FRAMEVIZ_HOST_PATH="$SDK/bin/frameviz-server"
./build/bin/timeline_points
```

C++17，单配置生成器如上，多配置生成器在 bin/Release 下。移动可执行文件时请带上同目录的 data 文件夹。将命令中的示例名换成下表任意一项。静态例在终端按回车退出，Timeline 点击「结束回放」退出。首次试用请在本机运行，勿分享带会话的地址。

|入口|动手试试|
|---|---|
|[timeline_points](python/timeline_points.py) · [C++](cpp/timeline_points/main.cpp)|点击高度峰值，再按下一步，从 #50 的 1 m 到 #51 的 0.9996 m。时间中点 1 s 对应 #71。输入 25 或 35 后按回车，核对 0.7500 或 0.9100 m。|
|[timeline_callback](python/timeline_callback.py) · [C++](cpp/timeline_callback/main.cpp)|选择最高点事件，回调按原始下标移动球心。|
|[trajectory_error](python/trajectory_error.py) · [C++](cpp/trajectory_error/main.cpp)|观察计划与实测高度差，#40 为 160 mm。加 `--negative` 查看 −160 mm。|
|[urdf_pose](python/urdf_pose.py) · [C++](cpp/urdf_pose/main.cpp)|独立打开双连杆，末端在 (0.3, 0.4, 0) m。|
|[robot_replay](python/robot_replay.py) · [C++](cpp/robot_replay/main.cpp)|读取[角度和速度](data/README.md)，#50 两轴速度相反，#100 均停止。|

拖动暂停定位，滚轮滚动多行，Shift 加滚轮局部缩放。键盘焦点在曲线区时左右键单步，空格切换播放。实线为最后成功提交的样本，虚线为预览或请求。更新出错时三维可能只完成部分调用。刷新会暂停，短暂断开可重连，关闭标签约 12 秒后自动退出。

## 改一个量，验证一个结果 / Change one variable

先复制示例目录，所有改动只在副本上做。下表路径从 examples/tools 开始。改动 C++ 或数据后执行 cmake --build build --config Release。每次恢复原文件后再试下一项。用“结束回放”退出。

Work in a copy of examples/tools. Use the commands above with the exercise name. Rebuild C++ after code or CSV edits. Restore the original before moving on. 事件 selects an event, 序号 accepts an index with Enter, 结束回放 exits.

1. **两秒的弧线 / A two-second arc.** [Python](python/timeline_points.py) · [C++](cpp/timeline_points/main.cpp). #50 = 0.5000 s, 1 m → #51 = 0.5202 s, 0.9996 m. At 1 s, #71 (1.0082 s) beats #70 (0.9800 s). Enter 35 to see 0.91 m. Type 25 and press Esc to stay at #35. 只改时间，保留坐标。Python 把 t = [2*x*x for x in u] 改成 t = [2*x for x in u]，C++ 把 t.push_back(2*u*u) 改成 t.push_back(2*u)。Use those linear timestamps to put #50 at 1 s on the same path.
2. **偏高还是偏低 / Above or below plan?** [Python](python/trajectory_error.py) · [C++](cpp/trajectory_error/main.cpp). Align time and coordinates first. 峰值 gives +160 mm at #40 or −160 mm with --negative. 误差保留正负，用绝对值找首次峰值。Python 在创建 Timeline 前插入 measured[17, 2] = plan[17, 2] - 0.2。C++ 在生成点的循环后、计算 difference 前插入 measured[17][2] = plan[17][2] - 0.2f; Verify #17 ≈ −200 mm, then remove the edit to restore #40. The SDK example with the same name uses a slider.
3. **停稳了吗？ / Has the arm stopped?** Run urdf_pose to verify tool0 = (0.3, 0.4, 0) m. In robot_replay, read shoulder and elbow at #50 (+1.1781 and −1.1781 rad/s), then #100 (both zero). 换 arm_motion.csv 时同时修改事件。If your solver already supplies world poses, use the next recipe, including the root and attachments. Let Timeline drive a bound tree alone.
4. [独立模型换数 / Change robot data](data/README.md). Read the local model instructions below before these optional labs.

“已连接”时模型可能仍在同步。回执确认提交，画面还要等待资源与绘制。刷新暂停。失败后先查最后成功样本与实际位置，再主动定位，避免重复补按。A connection can precede mesh loading. An acknowledgement can precede display. Check for partial writes after a failed callback.

## 换成自己的世界位姿

已有外部 FK 时可直接用骨架，边可乱序。每个世界位姿把该节点坐标变换到世界，长度为 m，输入要包括根和固定节点。把下面片段放在已创建手动 View 的程序中。一次 set_poses 或 setPoses 批量设置整棵树。挂在末端的轴跟随父节点，不再手算它的世界变换。若已成功加载普通 URDF，arm 也可以直接用其返回对象，按模型的完整节点名称给位姿。遇到非标准从动参数或不支持的从动关系时用纯骨架，运动关系由调用方求值。

```python
import numpy as np
from frameviz import tools as ft

def preview(viz):
    arm = ft.skeleton(viz, [("elbow", "tool"), ("base", "elbow")])
    world = {name: np.eye(4) for name in arm.links}
    world["elbow"][0, 3] = .4
    world["tool"][0, 3] = .7
    viz.add_axes(parent=arm.links["tool"], length=.08, radius=.002)
    arm.set_poses(world, space="world")
    return arm
```

```cpp
#include <frameviz/tools/skeleton.hpp>
namespace ft = frameviz::tools;

ft::Skeleton preview(frameviz::Viz& viz) {
    auto arm = ft::skeleton(viz, {{"elbow","tool"},{"base","elbow"}});
    ft::Poses world{{"base",{}},{"elbow",{{.4f,0,0}}},{"tool",{{.7f,0,0}}}};
    frameviz::SceneNodeOptions axes;
    axes.parent = arm.links.at("tool");
    viz.addAxes(.08f,.002f,{}, {0,0,0,1},axes);
    arm.setPoses(world, frameviz::TransformSpace::World);
    return arm;
}
```

首次 Viewer 接入后用 `viz.reset_camera()` 或 `viz.resetCamera()` 取景一次，后续交互不复位。完整订阅写法见 [Python](python/robot_replay.py) 和 [C++](cpp/robot_replay/main.cpp)。ready 表明连接可用，异步网格未加载完时应待其加载后再取景。

回放时把 preview 传入的 viz 换为 tl.viz 或 tl.viz()。将逐帧位姿表交给 `tl.poses(arm, frames, space="world")` 或 `tl.poses(arm, frames, frameviz::TransformSpace::World)`。所有轨迹、曲线、回调和树注册完，才可用 `tl.seek(index=0)` 或 `tl.seek(0)` 定位，然后调用 show。已绑定的树只由 Timeline 驱动。先按最近样本定位，播放时取不晚于时钟的样本。密集路径请用二维曲线或序号确认。

### 把同一组世界位姿放进回放

上面的 preview 可以单独使用，末端应在 (0.7, 0, 0) m。将以下代码接在同语言的 preview 定义后，运行 replay()。选择事件后，整棵树沿世界 y 方向平移 0.2 m，末端应在 (0.7, 0.2, 0) m。

```python
def replay():
    tl = ft.Timeline([0., 1.])
    arm = preview(tl.viz)
    frames = []
    for y in (0., .2):
        frame = {name: np.eye(4) for name in arm.links}
        for name, x in zip(("base", "elbow", "tool"), (0., .4, .7)):
            frame[name][:3, 3] = [x, y, 0.]
        frames.append(frame)
    tl.poses(arm, frames, space="world")
    tl.event("平移", index=1)
    tl.show()
```

```cpp
#include <frameviz/tools/timeline.hpp>
void replay() {
    ft::Timeline tl({0.,1.});
    auto arm = preview(tl.viz());
    std::vector<ft::Poses> frames;
    for (float y : {0.f,.2f})
        frames.push_back({{"base",{{0,y,0}}},{"elbow",{{.4f,y,0}}},{"tool",{{.7f,y,0}}}});
    tl.poses(arm, frames, frameviz::TransformSpace::World);
    tl.event("平移", 1);
    tl.show();
}
```

局部位姿把节点坐标变到父帧。世界位姿会按同一帧的父位姿取逆再左乘。C++ 四元数顺序 xyzw。URDF 转角为 rad，平移为 m，轴在关节系中，传入的 names 顺序对应数组列，可查 arm.names 和 arm.links。无 visual 时 arm.preview 为真，显示骨架。限位外的值保留并提示。

试着在绑定前从第二帧删除 tool，检查错误是否包含 #1 和 tool，补齐后可重新绑定。把模型路径换成 missing.urdf 可检查路径提示。坏网格不会自动转骨架，异步解码是否成功请另看 Viewer。遇到非标准从动参数或耦合关节，请改用已算好的外部 FK。

## 可选模型实验 · Optional model labs

模型独立提供，先确认有权使用。此预览仅从本地镜像读取固定包。维护者把两份 ZIP 放在同一目录，在该目录执行 `python3 -m http.server 48739 --bind 127.0.0.1`。C++ 读者可直接使用维护者提供的镜像或校验过的解压目录，无需 Python。运行命令接上 `--model-dir "/绝对路径/fr3"` 或 `--model-dir "/绝对路径/g1"` 可替代下载。C++ 的 PATH 中需有 CMake ≥3.21 来复核文件。启动器通过独立参数调用 CMake，不拼 shell 命令。

首次命令将包和成员与 data/models.json 比对，成功才显示。再次运行换成 `--offline`，共用用户目录下的 .cache/frameviz-models。可加 `--cache DIR`。默认不联网。中断后重新执行下载，若已启用的目录损坏则新选空缓存并保留原件。只使用可信清单及资源，不要修改摘要来跳过错误。

### 腕部停住后，两指还在动吗？

选择所用语言运行一行。

```sh
.venv/bin/python python/fr3_gripper.py --download
./build/bin/fr3_gripper --download
```

先看灰白手掌和两枚黑色指尖。切换「闭合前」与「最小间距」，#35 和 #60 的腕姿相同，两指**关节原点**间距从 60 mm 降到 20 mm。到 #100 重新张开。右指原点绕 z 旋转 π，因此两边局部 +y 指向相反，乘数均为 +1。不要添加从动列或反转符号。用自己的 time_s、七列 rad 和 fr3_finger_joint1 位移 m 替换 fr3.csv。最小值取首次，之前的最大值取最后一次。这段合成运动没有工件，不测净空或抓力。

只需静态本体时，在现有 Manual View 上加载同包的 arm.urdf。Python 用 `arm = ft.urdf(viz, folder/"arm.urdf")`，再执行 `arm.set_joints([-.13,-.62,.04,-2.1,.06,1.5,1.76], names=arm.names)`。C++ 用 `auto arm=ft::urdf(viz,folder/"arm.urdf");` 和 `arm.setJoints({-.13,-.62,.04,-2.1,.06,1.5,1.76},arm.names);`。link8 是法兰，带手版的 TCP 位于掌心坐标系 +z 方向 103.4 mm。

### 右手最高时，肩关节转了多少？

```sh
.venv/bin/python python/g1_reach.py --download
./build/bin/g1_reach --download
```

找到画面左侧右手上的橙色球。球心对应第一条曲线「右手测点上升（记录）」的测点。选「最高点」，对比前后各一帧，#50 的 right_rubber_hand 原点沿固定骨盆坐标系 z 轴比起点高 512.2695 mm，肩俯仰 −1.38 rad。事件按手高首个最大值计算。腰部和右肩、肘也一起运动，末帧回到起点。窄屏可收起曲线再用滚轮放大。面部开口来自源模型。

**换数据后先查手高。** 第一条曲线和事件读的是记录列，不会随关节列自动重算。先备份 data/g1.csv。首列 time_s 严格递增，29 个关节角按名称匹配，单位 rad，顺序可换。最后一列 hand_z_m 是同一行姿态下 right_rubber_hand 原点在固定骨盆坐标系中的绝对 z（m）。用自己的 FK 更新此列，或参考 data/samples.py 中 frames 的计算。若记录含移动根，请改用上文世界位姿配方，外部 FK 应包含每帧完整基座、固定关节和附件。

换好后选择一端执行。以下使用已有缓存，也可将 --offline 换成 --model-dir DIR。C++ 先重建以同步 data。

```bash
.venv/bin/python python/g1_reach.py --check --offline
cmake --build build --config Release
./build/bin/g1_reach --check --offline
```

--check 放在首位。程序逐行设置关节并从本机 SDK 回读右手世界 z，不开页面。差值超过 0.00001 m 时退出非零并打印第一个错配样本（从 #0 起）、记录值和 FK 值。修正后重查，看到 Verified 再去掉 --check 回放。普通回放不逐行查询 SDK，峰值并列时取最早样本。示例不验证平衡或行走。

两份 CSV 都用逗号分隔，首行保留原列名。数值用有限的十进制数，可带正负号、小数点和 e 或 E 指数。不要使用数字分隔符、引号、注释、空字段、空行或行尾逗号。支持 LF 和 CRLF。

### English walkthrough

Use one command per language above with a trusted local mirror or replace --download with --model-dir DIR. C++ uses CMake 3.21+ for verification. Both clients share a content-addressed cache. Run again with --offline. FR3 compares the last maximum before the first minimum. Select #35 then #60. Joint origins move from 60 to 20 mm apart at a fixed wrist. Supply seven angles in radians and one slider in metres. G1 locates the first maximum of hand height, #50, +512.2695 mm at −1.38 rad shoulder pitch. Replace the 29 joint columns by name, preserve seconds, and recompute hand_z_m in world coordinates with the fixed pelvis. Use external world poses for a moving base. The orange sphere marks the hand link origin plotted in the first chart. Both recordings are synthetic. Use plain comma-separated fields and finite decimal numbers with optional sign and exponent. Keep the original column names. Omit comments, quotes, underscores in numbers, empty fields and blank lines.

The first G1 curve uses recorded height. After replacing the CSV, rebuild the C++ target to copy the data. Run the matching command above with --check first. It compares every row with the SDK world z at the hand, stops on the first mismatch over 10 µm and prints its zero-based index. Fix the column before replaying. The C++ checker runs without Python.

### 先找到测点，再看曲线
在 1366 × 900 的窗口里打开 G1，选择“最高点”。橙色球标记右手固定坐标系的原点。第一行是相对第一帧上升的毫米数，绝对高度在 CSV 的 hand_z_m。第二行是肩关节角。换记录后先运行 --check，再按固定站姿校准地面。删除示例里标注为 Optional 的配色段可保留原色。
FR3 先看 #35，再到 #60。两指原点间距由 60 mm 减到 20 mm，不代表物体与指尖之间的间隙。
宽屏采用左右布局，窄屏回退。环境与布局可分别改动，见 [Environment](../../docs/ENVIRONMENT.md)。

## 从读数回到输入 / From output to input

从 examples/tools 运行上面的任一语言命令，替换文件名或目标名。Start in examples/tools. Substitute each name for timeline_points in the command above. Use 事件 (event), 序号 (index, Enter), 下一步 (step) and 结束回放 (end). Press Enter in the terminal to exit urdf_pose. Rebuild C++ after changing its code or CSV.

|问题 / Question|先核对，再修改 / Check, edit and recover|
|---|---|
|timeline_points · 为什么 1 s 不是 #50？|Quadratic time gives #50 at 0.5000 s and #71 nearest 1 s. Keep one increasing time per xyz row (m). Check lengths before replay.|
|timeline_callback · 需要重建球吗？|Create it once. At #50 the event updates world z to 1 m. Edit the height array in metres. If the callback fails, inspect partial writes before a new seek.|
|trajectory_error · 哪一帧偏差最大？|#40 gives +160 mm or −160 mm with --negative. Replace both paths in metres at the same times. Compare measured z minus planned z. Equal absolute peaks use the first index. Check axis and sign if reversed.|
|urdf_pose · 末端在哪？|Expect (0.3,0.4,0) m. Change named joint angles in radians. Check names, URDF-relative files and package mappings. Missing visuals use a skeleton. Broken meshes need repair. Use external FK for unsupported coupling.|
|robot_replay · 是否停稳？|At #50 velocities have opposite signs. Both are zero at #100. Replace seconds, angles (rad) and velocities (rad/s) in arm_motion.csv together. Recompute the two fixed event indices and verify names and units.|
|fr3_gripper · 是否真的夹住？|Check #35 and #60 for joint gaps of 60 and 20 mm. Edit finger input to 0.035 and 0.0075 m for 70 and 15 mm. Check mimic and the first minimum. This does not measure contact.|
|g1_reach · 橙球为何移动？|The marker follows the hand origin. At #50 (2 s) it has risen 512.2695 mm. After resampling all columns, run --check, correct the first reported hand_z_m mismatch, then inspect the new peak.|

换数据时 robot_replay 的 #50 与 #100 需按自己的速度峰值与停止样本重写。trajectory_error 由同一对坐标计算带符号误差，并列取首个绝对峰。两套模型的[数值格式与诊断](data/README.md)仅用于教学输入。
