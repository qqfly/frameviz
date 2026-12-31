# Python 安装与分发

## 0.7.0 本机预览

按[同批文件安装](CANDIDATE.md)一次。发布后使用 `pip install frameviz`。`import frameviz as fv` 只导入基础模块，回放和机器人示例使用 `from frameviz import tools as ft`。Timeline 网页随 wheel 安装，外部模型、桌面应用和导出使用的浏览器仍按需准备。

## macOS 和 Ubuntu 0.6.0 安装

Apple 芯片 Mac 和 Ubuntu 22.04／24.04 x86-64 需要 Python 3.9 或更高版本。从 0.5 升级时，先结束当前会话并退出旧版 Host，再按[升级说明](COMPATIBILITY.md#upgrading-to-06)同步更新各组件。

```sh
python -m pip install frameviz==0.6.0
python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

wheel 已包含本机 Host 和浏览器 Viewer。已有同版本桌面 App 时，`fv.open()` 优先打开原生窗口，否则打开浏览器。无桌面 Ubuntu 会打印私有 Viewer 地址。运行时无需联网。

如果想用原生窗口，可运行 `python -m frameviz install-host`，也可在 Notebook 中调用 `fv.install_host()`。安装器会校验并安装当前版本的 App。提前下载的配套归档可通过 `install-host --path ARCHIVE` 离线安装。Ubuntu 实体机显卡与原生交互待验收。

源码开发使用 `pip install -e ./packages/frameviz-py` 和当前源码目录的本地构建。自定义目录里的运行时可通过 `install-host --path PATH` 注册。[完整安装说明](INSTALLATION.md)

## 各平台和产物

| 用法 | 安装入口 |
| --- | --- |
| Apple 芯片 Mac、Ubuntu x86-64 Python | [PyPI 0.6.0](https://pypi.org/project/frameviz/0.6.0/) 或 [GitHub Release](https://github.com/qqfly/frameviz/releases/tag/v0.6.0) 中对应平台的 wheel |
| Mac 和 Ubuntu 原生窗口 | [配套 App](INSTALLATION.md#optional-desktop-app)，Ubuntu 还可使用 Release 的 `.deb` |
| 无桌面 Ubuntu | 平台 wheel 内的 Host，可通过 [SSH 转发](INSTALLATION.md#standalone-host-and-browser)查看 |
| C++ | [Mac 或 Ubuntu 的预编译 SDK](INSTALLATION.md#c-sdk) |
| Windows x64 | [0.6.0 独立试用](INSTALLATION.md#earlier-060-windows-trial) · [0.7.0 候选包](INSTALLATION.md#windows-x64-preview) |

## 示例

可直接运行[仓库里的案例](../examples/README.md)，也可以下载与当前 SDK 版本匹配的 Python／C++ 共用示例 ZIP：

```sh
python -m frameviz download-examples --output ./frameviz-examples
```

命令只请求当前 SDK 版本的 ZIP，核对归档和清单中的 SHA-256，再解压到新目录。也可以从 [GitHub Release](https://github.com/qqfly/frameviz/releases) 手动下载。构建验收可用 `--asset-base` 指定提供两个文件的 HTTPS 或本机 HTTP 目录。[运行示例](../examples/DOWNLOAD.md)。

## 可选依赖和公开发行

Python SDK 的最低版本为 3.9。pip 为解释器选取兼容的 NumPy 和 websocket-client。离线安装需准备目标解释器适用的依赖 wheel。

PNG 截图和教程 HTML 导出使用 `capture` extra。可在 wheel 路径后加 `[capture]`，然后运行 `python -m playwright install chromium`。Linux 还需满足 Chromium 的系统依赖。
