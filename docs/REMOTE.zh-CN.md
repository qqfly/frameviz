# 远程开发与实时分享

[Ubuntu ARM64](UBUNTU_ARM64.md) 是 0.7.1 的新增平台。22.04 和 24.04 使用独立 Host、浏览器 Viewer 和完整 C++ SDK，可通过 SSH 查看。此架构不提供原生桌面应用。

在标准 Viewer 中，启用快捷键后，按 **H** 可展开或收起快捷键帮助。

[与 Coding Agent 协作](../README.zh-CN.md#与-coding-agent-协作) · [检查与复制](VIEWER_INSPECTION.zh-CN.md)

[English](REMOTE.md) · 本文适用于 0.7.1，协议系列为 0.7。请配套使用 SDK、Host 和 Viewer，已发布的 0.6.0 不包含这些新增能力。

**先核对组合。** 旧 SDK 接新 Host 仍可能把裸文件名当网页地址，同名资源会加载成另一个模型。新 SDK 接旧 Host 时本地注册失败，分享策略无法确认。即使协议都显示 0.7.0，也要核对 Python 实际导入包、C++ 链接库、运行中进程与随附网页的来源。不能确认就停止相关操作，不自动切换来源或启动另一台 Host。

## 从自己的电脑看原场景

工作站上的程序保留 Viz 实例。另一终端先用 `fv.list_hosts()`、`fv.list_views()` 核对 Host、View 和 Scene。有多个 Host 时指定目标回环地址，并使用该实例的发现记录。

```cpp
auto v = frameviz::Viz::open("ws://127.0.0.1:9527", "Station", 900, 600, true,
                             std::nullopt, frameviz::WindowMode::Manual);
v->addBox();
auto personal = v->getViewerUrl();
```

```python
import frameviz as fv
v = fv.connect(url="ws://127.0.0.1:9527", view_id=selected_view)
personal = v.get_viewer_url()
robot = v.load_mesh("robot/arm.dae", name="Robot")
```

本人地址包含 Host 完整访问凭据。仅交给本人私有界面，避免日志、聊天和命令历史。无桌面启动不再打印它。假设原 HTTP 和 WS 分别为 8080、9527，在 Mac 执行 `ssh -N -L 18080:127.0.0.1:8080 -L 19527:127.0.0.1:9527 user@station`。按实际端口替换，选择空闲的本地端口。浏览器打开本人地址时把 HTTP 端口改为 18080、`ws_port` 改为 19527，保留 View ID 和片段。这样不占用本机已有 Host 的端口。

Python `fv.WindowMode` 和 C++ `frameviz::WindowMode` 提供 Manual（0，手动）、Browser（1，浏览器）、PreferDesktop（2，先试桌面再用浏览器）。旧整数和共享 View 调用保留。Python 省略或 None 优先同发行版本的 App，不匹配会提示并改用浏览器。显式 2 尝试协议兼容的桌面，C++ 默认 2。SSH 不会让工作站自动在 Mac 启动 App。共享 Scene 的新 View 有独立相机。同一 View 多开交互页可能造成查询歧义。

## 从工作站带上模型

- 裸文件名及相对或绝对路径由调用端 SDK 读取，相对路径以进程工作目录为准。支持中文、空格和原生路径对象，路径对象固定走文件。Windows 可用 `r"C:\模型\arm.stl"` 或 `std::filesystem::path`，盘符不当协议。
- 完整 HTTP(S) 由每一页自行请求，仍受可达性和 CORS 限制。旧网页相对地址改写为 `v.load_mesh(url="/assets/arm.stl")` 或 `v->loadMesh(frameviz::WebUrl{"/assets/arm.stl"})`。只传一个来源，失败不切换。访客域名下相对地址可能不可用。访客不接收带查询参数或片段的模型地址。不要把密钥写进资源。
- DAE 使用 UTF-8，直接在图像引用中写相对 PNG、JPEG 或 WebP 文件。默认限模型目录树，按 DAE 目录解析，不上探、不扫描目录、不跟随外部地址、不支持 DTD。跨目录时用 `v.load_mesh("robot/meshes/arm.dae", asset_root="robot")`。C++ 在节点选项后传根目录，如 `v->loadMesh("robot/meshes/arm.dae", {}, {0,0,0,1}, {1,1,1}, std::nullopt, {}, "robot")`。主文件和依赖解析软链接后都须在获准目录内。使用稳定、可信的文件。
- 单文件最多 4 MiB，每包最多 6 MiB、32 张纹理，Host 在用对象的编码资源总上限 64 MiB。不可变副本随授权连接交付，晚加入也可见。改贴图需重新加载。删除释放当前对象持有的副本，已冻结截图保留自己的副本。弱网大包可能增加延迟。
- 区分 SDK 读取错误、Host 注册拒绝和单页渲染状态。只留原交互页，用 `v.get_model_status([robot])` 或 `v->getModelStatus({robot})`。访客、截图与离线导出分别加载。备好 capture 依赖后可用 `v.screenshot("part.png")`、`v.export_html("lesson.html", animation=tracks)`。

## 临时邀请同事

**访客能取得原始几何、隐藏层级、名称和后续更新。** 隐藏无法保密，请先核对模型内容、作者元数据及画面文字。不能交付这些信息就关闭分享。只在可信局域网或 VPN 使用，HTTP/WS 自身没有传输加密。持链接者可开多页，分别私下交付。

```python
a = v.share_readonly(address="127.0.0.1", ttl_seconds=1800)
b = v.share_readonly(address="127.0.0.1", ttl_seconds=1800)
# 仅通过获准渠道分别交付 a.url、b.url
active = v.list_shares()
v.revoke_share(a.id)
```

收到新邀请请用新标签页打开。复用旧标签页时，请在换成新链接后刷新。

示例仅回环。跨机显式指定工作站可达网卡的 IPv4。默认按需选择一个端口供 HTTP 和 WS 共用，也可传 `port=`。后续复用该监听，冲突返回错误。每台 Host 最多 128 份邀请、16 个访客连接，期限 1 至 86400 秒。C++ 用 `shareReadonly(address, seconds)`、`listShares()`、`revokeShare(a.id)`。列表只有管理信息，链接仅签发时返回。接入脚本退出不影响原 View 的授权。最后一份结束后回收端口。旧 `--lan-address` 和 `get_lan_view_link` 单独常驻，不用于限时诊断。

限时邀请从原窗口的世界机位、投影和裁剪开始。访客使用本机默认操作，可旋转、平移、缩放、使用快捷键和仅聚焦本页。业务窗口的挂载和输入限制继续生效，不会随访客操作改变。访客可检查隐藏原因和本页加载。

同一页面在 15 秒内用同一有效邀请重新完成同步，若仍是相同绑定、普通透视投影与裁剪参数不变，会沿用访客调整过的机位。未调整机位、刷新、使用另一邀请或使用正交、标定针孔投影时，以新快照为准。断线会清空检查选择，重连不会恢复对象引用。

旧 LAN 界面仍筛掉隐藏项。访客不参与业务输入、控件、就绪及复制。断开后画面过时，收到完整快照才恢复检查。反复中断会退避暂停，可手动重新连接。明确拒绝后需新邀请。清屏重画保留分享。显式重绑（包括同一 Scene）、销毁 View、Scene 或重启 Host 都会使旧邀请失效。

## 正式应用自己决定

启动专用独立 Host，隔离 HOME 和发现文件。禁用分享传 `--ws-port PORT --sharing off`，独占审批传 `--sharing application` 并仅给子进程提供至少 32 字节的随机 `FRAMEVIZ_SHARE_KEY`。核实 PID 和端口，发送首批数据前检查 `v.get_sharing_policy()` 或 `v->getSharingPolicy()`。策略不符或不支持立即停止，不能退回自动发现的开发 Host。管理密钥只留在后端，三个方法均显式传 `manager_key=`，C++ 放在最后一项，签发时端口可传 0。不要交给 Vue、发现文件或链接。

换工单先暂停签发，逐个核对暴露该 Scene 的所有 View，撤销全部相关邀请并等确认。结果未知时查列表并重试。确认前连单独一次 `update_points` 也不要发送。已送达或进入对端缓存的数据无法追回，业务状态仍由应用处理。开发环境信任本地 SDK，同账户终端权限由操作系统和上层应用隔离。
