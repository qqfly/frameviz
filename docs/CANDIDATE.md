# FrameViz 0.7.0 · 未发布草案 / Unreleased notes

**一次安装。** 同一份 FrameViz 提供绘图、Timeline、URDF 和 Skeleton。首次练习可离线。看夹爪或抬手时才需要独立模型。此处的本地包供 macOS arm64 开发复验，Ubuntu 22.04、24.04 x86-64 和 Windows x64 还需各自的实装验收。

**Install once.** FrameViz includes drawing, Timeline, URDF and Skeleton. The first five labs work offline. Only the two robot labs use separate models. This private kit targets Apple Silicon. Ubuntu 22.04 and 24.04 x86-64 and Windows x64 preview need separate verification.

升级或更换 C++ SDK（含同版本换包）时，建议新建 CMake 构建目录。Use a fresh CMake build directory when switching C++ SDKs, even at the same version.

## 网页下载 / Flat downloads

[网页安装步骤 / Flat kit instructions](INSTALLATION.md) · 同批文件与校验表在同一目录时使用 --find-links .。The local NumPy wheel requires Apple Silicon, macOS 14+ and CPython 3.14. If pip finds no matching distribution, check the current directory, interpreter and architecture before retrying.

## 完整发行目录 / Complete distribution only

在已校验的发行目录执行，使用与依赖 wheel 匹配的 Python（本批 NumPy 为 CPython 3.14）。两条路线独立。Run from the verified kit with an interpreter matching the dependency wheels. Choose either language. Extract examples once.

```sh
shasum -a 256 -c SHA256SUMS
unzip FrameViz-0.7.0-examples.zip -d lessons
python3.14 -m venv lab
lab/bin/python -m pip install --no-index --find-links wheelhouse frameviz==0.7.0
lab/bin/python lessons/examples/python/environment.py
lab/bin/python lessons/examples/tools/python/timeline_points.py
```

```sh
mkdir sdk
tar -xzf FrameViz-0.7.0-cpp-sdk-macos-arm64.tar.gz -C sdk --strip-components=1
export SDK="$PWD/sdk" FRAMEVIZ_HOST_PATH="$PWD/sdk/bin/frameviz-server"
cmake -S lessons/examples/cpp -B basic -DCMAKE_PREFIX_PATH="$SDK"
cmake --build basic --target environment
./basic/environment
cmake -S lessons/examples/tools/cpp -B playback -DCMAKE_PREFIX_PATH="$SDK"
cmake --build playback --target timeline_points
./playback/bin/timeline_points
```

Use one C++17 SDK for both examples. Only URDF needs the XML library (system XML on macOS, libxml2-dev on Ubuntu). Keep basic and playback in separate build paths, especially for the two trajectory_error programs. See [SDK examples](../examples/DOWNLOAD.md), [Tools lessons](../examples/tools/README.md) and [API](../packages/frameviz-tools/README.md).

## 这一帧在哪里 / Which sample?

点曲线最高处核对 #50、0.5000 s、1 m。单步到 #51，时间 0.5202 s，高度 0.9996 m。时间按序号的平方增长，1 s 最近的是 #71。输入 25 按 Enter 得 0.75 m。换成自己的秒值时保证时间严格递增，每列等长。回调只更新已建对象。切勿把请求当作成功，出错时 SDK 可能已写入一部分。检查后重新定位。点击结束回放退出。

Click the peak at #50 and advance once to #51. The clock is quadratic, so the nearest sample to 1 s is #71. Press Enter to apply an index. Replace the increasing seconds and equal-length positions in metres. The main-thread callback updates existing objects. On failure the last successful index stays put even if the SDK has partially updated the scene. Inspect and retry. 结束回放 ends the session. Rotate the 3D view freely. Automatic 3D lookup is deferred.

## 外观和迁移 / Appearance and migration

默认 Technical 看穿网格。Studio 实体地面从上方遮挡，淡影仅作位置参考。Minimal 不设地面。环境按场景共享，相机、质量与界面按 View 设置。两端覆盖、继承、清除、重置与 DAE 透明度见 [Environment](ENVIRONMENT.md)。Technical uses a see-through grid. Studio uses a solid surface and approximate contact cues. Minimal removes the floor. Lighting and ground are shared, cameras and quality are per View. Use quality for explicit antialiasing.

1. 结束自己的旧会话，撤回仍有效的分享。End your sessions and revoke invitations. Clearing objects leaves sharing active.
2. 0.6 与 0.7 协议不通。同批更换 Host、Viewer、SDK。使用旧预览的用户请新建环境，按上文一次安装。Replace Host, Viewer and SDK together. Start in a fresh environment, even for another 0.7.0 preview.
3. 重新编译 C++，刷新页面，重新生成离线课件。旧快照无转换保证。Rebuild native clients and offline lessons and reload tabs. Old snapshots are incompatible.
4. 裸路径由 SDK 本机读取。Use url= in Python or frameviz::WebUrl in C++ for relative web assets. Check the current Host before retrying a failed connection.

## 嵌入限制 / Embedding

检查模式优先捕获。画布消费滚轮，晚注册的冒泡监听可能收不到，避免重复缩放。切换质量档重建画布时检查会退出，请按当前状态重新进入。Inspection takes capture priority. The canvas consumes wheel events, so late bubble listeners may miss them. Avoid a second zoom handler. Re-enter inspection after a quality change replaces the canvas.
