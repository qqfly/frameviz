# 故障排查

[0.7.0 本地安装、曲线回放与迁移 · Private kit, Tools and migration](../docs/CANDIDATE.md) · Unreleased. Use the local kit first. Public installation commands apply to released versions only.

## 找不到运行环境

Apple 芯片 Mac 和 Ubuntu x86-64 的平台 wheel 自带独立 Host 和浏览器 Viewer。先在运行脚本的环境执行 `python -m frameviz runtime-info`。想用原生窗口时，在有桌面的环境运行 `python -m frameviz install-host`，再执行 `fv.open()`。详见[安装说明](INSTALLATION.md)。

若曾手动设置 `FRAMEVIZ_HOST_PATH` 或 `FRAMEVIZ_TAURI_APP`，检查它是否仍指向有效的 FrameViz 可执行程序。显式路径优先于自动搜索，错误时会直接报错。SDK 不从任意 PATH 目录猜测同名程序。

## 版本不兼容或认证失败

0.5 和 0.6 协议不能混用。同一 `major.minor` 下允许不同补丁版本。请先保存工作，退出旧 Host，更新 SDK 及配套 App，再重新启动脚本并刷新页面。C++ 程序需要重新编译，嵌入应用也要重新构建 Viewer。

凭据由当前用户的运行环境写入发现文件，SDK 自动读取。使用运行环境配套 SDK，并确认连接的是目标实例。不要公开复制 `host.json` 或带 `#token=` 的链接。手动启动的 App 不会被 SDK 退出逻辑关闭；需要退出时用该 App 自身的退出入口。

## 原生窗口打不开，或机器没有桌面

桌面上可显式改用：

```python
viz = fv.open(window_mode=1)
```

这会绕过原生窗口入口，使用运行环境自带的 Viewer。无 `DISPLAY` / `WAYLAND_DISPLAY` 的 Linux 会自动选独立 Host 并打印链接。远程机器需要同时转发 HTTP 和 WebSocket 两个端口，详见[安装说明](INSTALLATION.md#standalone-host-and-browser)。不要把开发服务器的 8080 地址当成所有运行环境的固定地址。

目前没有完成包含 Ubuntu 系统、GPU、驱动组合的 WebKitGTK 故障复现，因此这里不列未经实测的显卡结论。报告窗口问题时，请记录这些条件、对应构建版本，以及同一场景改用浏览器后的结果。

## 模型、截图或相机没有预期结果

- 后台截图单独加载资源。一个模型失败就可能导致整张 PNG 生成失败。先在[原页面查询模型](INSPECT.md#刚加的物体在哪里)，检查资源路径和访问条件。同一 URL 的多个失败句柄可能显示不同的简短错误，优先核对加载状态和实际请求。
- `fit_object` 对空子树、隐藏目标或仍在加载的可见模型保持原机位。等加载完成后再显式聚焦，过渡结束后检查 `get_camera_pose()`。实时查询超时表示没有拿到回复。把窗口恢复到前台后重试，保留首次异常和窗口状态。
- 若系统浏览器启动器报错，C++ 会抛出异常并释放新 View。Python 可能等到超时后返回。用 `viz.wait_for_viewer(timeout=5)` 确认是否已有可用页面。

## 程序退出、启动超时或 Viewer 地址缺失

SDK 启动的程序会写私有启动日志，失败信息中给出日志路径。默认在发现文件所在目录，文件名为 `startup-*.log`；日志可能包含临时私有链接，分享前先去掉令牌。保留首次失败日志，检查其中的实际退出原因，不要只保留一次重试成功的结果。

Viewer 地址必须属于当前连接的运行环境。若旧程序没有发布地址，升级配套运行环境；SDK 不会猜测其他 HTTP 服务的地址并把令牌交给它。`window_mode=0` 可用于应用自行管理页面的接入方式。

## Mac 下载后被系统拦截

先核对发行来源和校验值，检查安装的 App 签名及公证票据。记录 macOS 版本、安装来源和完整错误，参见 [Mac 安装与验证](MACOS.md)。
