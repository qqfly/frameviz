# FrameViz Inspect · 候选复核入口

2026-12-14，macOS arm64 开发侧自测。基线 17c3232，分支 feat/frameviz-inspect。请用包含本文件的最终候选复核，记录实际 HEAD。各批次首次提交供差分定位。Gemini 已独立评审 464447f。后续边界修复已完成开发侧自测，待独立复审。尚未开展真实未知故障盲测或跨平台发布验收。

| 范围 | 提交 | 复核入口 |
|---|---|---|
| 生命周期、输入与上传 | 841bc37、5579608、3fc999b | [第一批](inspect-01.md) |
| 动态几何、拾取与快照查询 | 8340abf、3fc999b | [第二批](inspect-02.md) |
| 故障保留与实验 | 191dc7f | [第三批](inspect-03.md) · [主持人手册](inspect-trial.md) |

本轮优先阅读[边界修复独立复审任务书](inspect-04.md)，其中列出了与 464447f 的差异、修复前后证据及新二进制摘要。

## 收尾复核重点

* 在 191dc7f 复现了模块级 destroy_view 缺少原生窗口身份。3fc999b 使用 Host 在销毁时给出的创建身份，需确认延迟关闭不影响同名新窗。
* 原来的显式查询回调未收到当前回复。复测 pick_info_response、pick_config_response 和 camera_pose_response。只允许当前绑定的对应回调执行一次，普通请求等待仍独立可用。C++ 同时注册回调和执行同步查询。
* 检查原生子窗口关闭时另有观察者、其他 View 仍显示同一 Scene、创建者稍后退出三者的组合。独立 macOS 测试应用已验证这些路径。点击系统关闭按钮、实际触控板及其他系统仍需人工或平台复核。
* 原锁文件中 vue-tsc 1.8.27 和 TypeScript 5.9.3 启动时报错。仅固定 Vue 开发包的 TypeScript 到 5.4.2。用冻结锁文件复跑类型检查，并确认滑条和 Vue 页面正常。

## 464447f 的本地结果

| 验证组 | 实际结果 |
|---|---|
| Python 单元及基础契约 | 392 通过，27 个默认关闭的集成测试另启 Host 全部通过 |
| 浏览器、控件、网络、相机及生命周期 | 96 通过 |
| Inspect、三组教学案例、盲测演练和 C++ 消费者 | 122 通过 |
| 隔离目录安装的 Python wheel 与重新链接的示例 | 34 通过，与上面用例有重叠 |
| Rust、Vitest、CTest | 25、212、30 通过。CTest 有 33 项禁用和 2 项性能测试跳过 |
| Vue 类型与打包、滑条构建 | 通过，另复测 7 项 UI 通过 |

受测 Host SHA-256 为 2b41b0f627c2450ed1135106c6173bf621900238c4fcf5e0a4abe2bfc5fcedee。临时原生应用程序为 f7bbb2fc22ea9810f4dfcb2f022b8a573914bd3b990c5b409577a277baf8ea7f。C++ 静态库为 0deefa4639f4d2e3475840e7ddf0dd843a7ba17c7a5bb6cf9668651634ebb293。开发 wheel 为 dc20aefa94b9fd74865b3ead5fe37b134a0c879f75d540d654083cde4e2c458f。

运行环境为 Python 3.14.3、Node 22.23.0、pnpm 10.27.0、Cargo 1.90.0 和 CMake 4.1.1。浏览器使用自动驱动的 Chromium。第一至三批任务书引用各自当时的二进制。上述三组 pytest 和 wheel 复测位于 Vue 工具链修订之前，Vue 修订后重跑了直接受影响的测试。测试中有 websockets 弃用警告。没有执行远端 CI、安装版覆盖测试、签名、公证或发布操作。

安装包版本仍沿用基线，协议为 0.6.0。开发 wheel 仅供隔离验证。请勿覆盖已有 0.5 系列安装。详见[兼容说明](../COMPATIBILITY.md)与[Inspect API](../INSPECT.md)。
