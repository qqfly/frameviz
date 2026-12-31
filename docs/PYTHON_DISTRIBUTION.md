# FrameViz 0.7.0 · Python 安装与分发

在新环境执行 `pip install frameviz`。如需复现本版示例，指定 `frameviz==0.7.0`。基础绘图使用 `import frameviz as fv`，上层工具使用 `from frameviz import tools as ft`。同一个 wheel 包含 Timeline 页面、独立 Host 和浏览器 Viewer。[安装、离线使用与升级](INSTALLATION.md)

Use a fresh environment and install FrameViz once. The same wheel includes the built-in tools. Select a wheel matching the target machine. Robot models, a desktop app and the Chromium environment for export are separate. See the [robot labs](../examples/tools/README.md) for local model preparation.

## 示例

可直接运行[仓库里的案例](../examples/README.md)，也可以下载与当前 SDK 版本匹配的 Python／C++ 共用示例 ZIP：

```sh
python -m frameviz download-examples --output ./frameviz-examples
```

命令只请求当前 SDK 版本的 ZIP，核对归档和清单中的 SHA-256，再解压到新目录。也可以从 [GitHub Release](https://github.com/qqfly/frameviz/releases) 手动下载。[运行示例](../examples/DOWNLOAD.md)。

## 可选依赖和公开发行

Python SDK 的最低版本为 3.9。pip 为解释器选取兼容的 NumPy 和 websocket-client。离线安装需准备目标解释器适用的依赖 wheel。

PNG 截图和教程 HTML 导出使用 `capture` extra。可在 wheel 路径后加 `[capture]`，然后运行 `python -m playwright install chromium`。Linux 还需满足 Chromium 的系统依赖。
