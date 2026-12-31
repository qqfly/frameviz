# FrameViz external application example

**Historical source app / 历史源码应用** · This walkthrough targets 0.6.0 only. The app is outside the 36 paired examples and has not been validated with 0.7.0. Use an isolated 0.6.0 checkout and matching runtime for these historical instructions.

以下步骤仅记录 0.6.0 源码环境。本批 0.7.0 请从 [双语言示例](../../README.md) 开始。

This example uses a Vue UI, a Python or C++ business backend, and FrameViz protocol 0.6.0. It demonstrates a synthetic six-axis fixture. See the root installation guide for source builds and local SDK packages.

Set `FRAMEVIZ_BUSINESS_TOKEN` to a random token of at least 32 characters before starting the backend. Supply it to the UI in the URL fragment as `business_token=<value>`. The Host Viewer credential is separate: `#token=<Host session token>&business_token=<business token>`. Do not write either value into source, build output, or persistent logs.

The backend validates a local Origin and the business token before sending state or accepting commands. The token authorizes this local example, including its configured viewer binding; fine-grained remote-user permissions are not implemented. Missing credentials fail closed.

The UI authenticates on the local business socket before binding a View.

Use `FRAMEVIZ_PYTHON` to select a Python interpreter, `FRAMEVIZ_HOME` for state, `FRAMEVIZ_RUNTIME_MANIFEST` for an explicit runtime manifest, and `CMAKE_PREFIX_PATH` for the C++ SDK. No internal installation directory is searched. The desktop sample creates its own ephemeral Host and authenticated business session.

Run `python3 scripts/generate_samples.py` from the project root to reproduce the MIT synthetic data. User-supplied model roots must be explicit; model assets are never inferred from another project.

## Run the synthetic model with either backend

Start a compatible local FrameViz Host and run these commands from the
repository root. Both backends use the same `data/models/sample_robot` folder.

```sh
pnpm --filter @frameviz/vue build
pnpm -C examples/apps/urdf_robot dev --host 127.0.0.1
```

In a second terminal, create a local business token and run one backend.

```sh
export FRAMEVIZ_BUSINESS_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
export URDF_MODEL_PATH="$PWD/data/models/sample_robot"

# Python route, from the virtual environment with the matching SDK
python -m pip install -r examples/apps/urdf_robot/python/requirements.txt
pnpm -C examples/apps/urdf_robot backend:py

# C++ route, after installing the SDK to .local/sdk
CMAKE_PREFIX_PATH="$PWD/.local/sdk" pnpm -C examples/apps/urdf_robot backend:cpp:build
pnpm -C examples/apps/urdf_robot backend:cpp
```

Open the Vite address with `?ws_port=<Host port>#token=<Host token>&business_token=<business token>`.
Adjust a joint and check both Visual and Collision. Use Home to return to the
starting pose. Stop the backend and Vite with Ctrl+C.

Python and C++ read meshes from the selected model tree on the backend. No asset server or `--asset-port` is needed. The business WebSocket is separate.

Python 和 C++ 后端直接读取指定模型目录，不再需要资产服务器或 `--asset-port`。业务 WebSocket 独立保留。

## Embedded desktop example / 独立桌面示例

At the repository root run `pnpm install --frozen-lockfile`. Use Node, pnpm, Rust, CMake and a C++17 toolchain. Prepare IXWebSocket (CMAKE_PREFIX_PATH or CMake FetchContent), Tauri 2 build dependencies and on Windows the WebView2 Runtime. From this example directory run

- `pnpm tauri:dev` to build and run the Vue interface with the C++ backend. Use the WebView inspector when debugging.
- `pnpm tauri:build` to create a local app in `desktop/`. Move the whole folder on Windows or the complete .app on macOS. Close the window to stop. Keep the matching backend with the app.

桌面开发和构建都使用本例 Vue 页面与 C++ 后端，由 Rust 独占启动和清理。无需预启 Host、Vite 或粘贴连接信息。浏览器和 Python 后端仍按上面的独立开发方式运行。Windows 需要系统 WebView2 Runtime，随包 Loader 不能代替它。产物供本地验证。
默认模型是合成六轴机械臂，Visual 用 DAE，Collision 用简化 STL。拖动 J2 后用 Home 复位。浏览器开发可用 URDF_MODEL_PATH 指定兼容目录，目录结构须与 sample_robot 一致。这里不实现任意 URDF 解析、碰撞检测或物理仿真。
