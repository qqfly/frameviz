# FrameViz 0.7.1 · 安装 / Installation

[Ubuntu ARM64](UBUNTU_ARM64.md) 是 0.7.1 的新增平台。22.04 和 24.04 使用独立 Host、浏览器 Viewer 和完整 C++ SDK，可通过 SSH 查看。此架构不提供原生桌面应用。

[Ubuntu ARM64](UBUNTU_ARM64.md) is supported on 22.04 and 24.04 starting with 0.7.1. The standalone Host serves a browser Viewer over SSH. This package has no ARM Linux desktop app.

一次安装包含绘图、Timeline、URDF 和 Skeleton。FR3 与 G1 模型另行准备。[选择示例](../examples/README.md) · [模型与外部 FK](../examples/tools/README.md)

**升级前**，保存工作并结束旧调试会话。0.6 与 0.7 协议不兼容。请使用同一发行版的 SDK、Host 和 Viewer。即使版本号相同，换包时也请使用新虚拟环境、空的 SDK 目录和新的 CMake 构建目录。

Save your work and end older sessions before upgrading. Use matching components, refresh any open Viewer and recompile C++ consumers. A running 0.6 Host cannot serve the 0.7 SDK.

## Python on macOS and Ubuntu

常规安装用 `pip install frameviz`。复现本版示例时，在新环境指定版本。Use Python 3.9+ on a platform with a matching wheel. Pin the version to reproduce these lessons.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install frameviz==0.7.1
.venv/bin/python -c "import frameviz as fv; from frameviz import tools as ft; print(fv.__version__, ft.Timeline)"
.venv/bin/python -m frameviz runtime-info
```

### 离线安装 / Offline installation

在联网环境中为目标系统和 Python 版本备齐 FrameViz、NumPy、websocket-client 的 wheel。离线安装前核对来源和每个文件的 SHA-256。将 `WHEELS` 设置为保存这些文件的目录。系统架构和 Python 版本必须与依赖匹配。

Collect the matching wheels for the target system and interpreter. Compare each file against its trusted checksum before installing. Point `WHEELS` at the wheel directory. With an entire distribution and its matching checksum file, verify from its root using `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links "$WHEELS" frameviz==0.7.1
.venv/bin/python -m pip check
```

[解压并运行双语言示例 / Run the examples](../examples/DOWNLOAD.md) · [Python 依赖 / Dependencies](PYTHON_DISTRIBUTION.md)

The wheel contains the local Host and browser Viewer. On desktop-supported platforms, `fv.open()` opens a native window if a desktop App from the same FrameViz release is available. Otherwise it warns with the install or update command and opens the browser. On a headless machine use `viz.get_viewer_url()` privately. Once installed, the wheel can start the browser workflow offline.

| Option | Behavior |
| --- | --- |
| Omit `window_mode` | Prefer a matching desktop App, or open the browser. |
| `window_mode=0` | Create the View without opening a window. |
| `window_mode=1` | Open the browser, or stay manual without a desktop. |
| `window_mode=2` | Try a protocol-compatible desktop App, then fall back to the browser. |

Press Ctrl+C to finish the standalone script. For interactive Python, run `viz.close()` when finished. Remote connections use the supplied endpoint.

### Optional desktop App

The bundled Host and browser Viewer can be used without the desktop App. Use `python -m frameviz install-host` only if a matching desktop release is available for your platform. Check the selected runtime before starting work.

### Inspect runtime selection

```sh
python -m frameviz runtime-info
```

This command shows the local runtime available for startup, with its source, executable path, release and protocol version. Legacy runtimes may report a release only. An incompatible protocol reported by an explicitly selected runtime causes both commands to fail with the path and actual protocol. If a release archive is needed, `runtime-info` shows the exact download URL without starting a Host or downloading anything.

## C++ SDK

解压与平台和工具链匹配的一份完整 SDK。基础绘图只链接 `frameviz::cpp`。要用回放和机器人组件，参考 [Tools](../packages/frameviz-tools/README.md)。URDF 组件需要 LibXml2。SDK 本身不需要 Python。

Extract one matching C++17 SDK. Point `SDK` to the extracted directory containing `lib/cmake/frameviz`. In the extracted examples directory, use the bundled Host by absolute path or install it with `./install-runtime.sh` from an SDK that provides the script.

```sh
export FRAMEVIZ_HOST_PATH="$SDK/bin/frameviz-server"
cmake -S examples/tools/cpp -B build -DCMAKE_PREFIX_PATH="$SDK" -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
```

For a basic consumer use `find_package(frameviz CONFIG REQUIRED)` and link `frameviz::cpp`. For optional components request `COMPONENTS timeline urdf` and link `frameviz::timeline` and `frameviz::urdf`. See the [C++ guide](../packages/frameviz-cpp/README.md).

## Source and standalone installations

To use this checkout's built runtime while developing Python:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ./packages/frameviz-py
```

Prepare the Viewer as shown in [Build from source](../README.md#build-from-source). Build the desktop runtime with `cargo build --locked --manifest-path packages/frameviz-host-tauri/src-tauri/Cargo.toml`, or the headless Host with `cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml`. FrameViz looks for the resulting runtime in this checkout. For a build in another directory, run `python -m frameviz install-host --path /absolute/path/to/frameviz` or pass the path to `FrameViz.app`. This registers the existing path for the current SDK. After moving or replacing a custom build, rerun the command. A source SDK without a release manifest does not select a download by version number.

The full C++ source build needs CMake 3.18+, a C++17 compiler and LibXml2 development files (libxml2-dev on Ubuntu). For a core-only source build use `-DFRAMEVIZ_BUILD_TOOLS=OFF`. SDK consumers can use the same complete archive without linking any Tools components.

```sh
cmake -S packages/frameviz-cpp -B .cache/cpp-release \
  -DCMAKE_BUILD_TYPE=Release -DFRAMEVIZ_BUILD_TESTS=OFF \
  -DCMAKE_INSTALL_PREFIX="$PWD/.local/sdk"
cmake --build .cache/cpp-release
cmake --install .cache/cpp-release
```

Consumers use `find_package(frameviz CONFIG REQUIRED)`, `frameviz::cpp`, and an explicit `CMAKE_PREFIX_PATH`. The install includes the selected transport library, headers, and license notices. Normal platform dependencies such as system threads and zlib may still be required.

Vue consumers use the three local SDK tarballs generated by `scripts/release/pack-js-sdk-tarballs.sh`. The devkit builder rewrites dependencies to its packaged tarballs. Do not assume registry versions have been published.

The portable installer verifies every manifest-listed file before installing into a prefix that does not exist. Uninstall deletes only unchanged owned files, preserves modified/user files and new empty directories, and does not modify shell profiles or global Python. It stages supplied packages; it does not claim to deploy and register a complete native runtime. Native installer/upgrade behavior must be accepted separately.

One Host owns each state directory. To run multiple Hosts, give every process and its clients a distinct `FRAMEVIZ_HOME` (or explicit discovery path), port, and log directory. Defaults are `~/.local/share/qqfly/frameviz` on macOS/Linux and `%LOCALAPPDATA%/qqfly/FrameViz` on Windows. Legacy state directories and global application names are not searched.

## Linux runtime discovery

`fv.open()` first authenticates a compatible running runtime. Only a missing local service may trigger startup; an incompatible version or a rejected token is reported without launching a replacement. Automatic startup checks known installations and source builds for compatible versions. An older installed App is skipped when a compatible runtime is available. An explicit `FRAMEVIZ_HOST_PATH` or `FRAMEVIZ_TAURI_APP` reports incompatibility for that runtime. Explicit WebSocket targets retain the requested endpoint.

On Linux without `DISPLAY` or `WAYLAND_DISPLAY`, the standalone executable is preferred. Its installed locations are `/usr/bin/frameviz-server`, `/usr/local/bin/frameviz-server`, and `~/.local/bin/frameviz-server`; arbitrary `PATH` entries remain excluded. With no display, `fv.open()` returns the scene context. On x86-64 with a desktop it prefers Tauri and uses a browser if a window cannot be opened. The Viewer address is read after startup, including automatically assigned ports.

The SDK leaves externally started runtimes under external management. A runtime started by the SDK stays alive while its launcher is running or any client is connected. After the launcher exits and the final client disconnects, the runtime discards its in-memory scenes and exits.

Browser links use only the Viewer address advertised for the connected runtime. A missing or mismatched address is an error, rather than a guess at a development server port. Failed view opening releases only the scene/view created by that call. Discovery updates replace a private file atomically; updates and shutdown preserve records owned by another runtime.

If you prefer a system installation, install the FrameViz runtime `.deb` once. Install the Python SDK wheel in each virtual environment that needs it. With a desktop session, the normal entry point is:

```python
import frameviz as fv
viz = fv.open()
viz.add_box()
```

No source checkout or executable-path variable is needed for the standard `.deb` installation. Python checks the known installed executable `/usr/bin/frameviz` before falling back to release/debug binaries in a source tree whose `project_id` and protocol version match this SDK. An installed runtime must be an executable file. SDK startup runs it with `--headless`; opening the scene window uses the existing authenticated control connection, so startup does not display the welcome page.

An explicit `FRAMEVIZ_TAURI_APP` overrides the automatic application search. `frameviz.host.find_host_executable()` also accepts `FRAMEVIZ_HOST_PATH`. Executables with the same name in an arbitrary `PATH` directory are not auto-selected. A missing or non-executable system installation does not prevent the source-build fallback. Wire-protocol compatibility is still checked when connecting.

This describes the discovery contract, not a claim that a particular Ubuntu installation or graphics driver has passed desktop acceptance. Clean Ubuntu 22.04/24.04 `.deb` installation and native-window checks are separate from simulated discovery tests.

<a id="windows-x64-preview"></a>

## Windows x64

Install the x64 wheel with `py -m pip install frameviz==0.7.1`. The optional MSI needs WebView2. For C++ extract `FrameViz-0.7.1-cpp-sdk-windows-x64.zip` and use MSVC x64 Release. Install zlib and, for URDF, libxml2 via vcpkg (`zlib:x64-windows`, `libxml2[core]:x64-windows`). Pass the vcpkg toolchain file and the extracted SDK prefix to CMake. Set `FRAMEVIZ_HOST_PATH` to the SDK's `bin\frameviz-server.exe` for standalone use. Use `.venv\Scripts\python.exe` instead of `.venv/bin/python` and the `Release` subdirectory of a multi-configuration build. A native desktop package may require the WebView2 Runtime. A standalone Host does not require a desktop installation.

## Installed runtime discovery for C++

`Viz::open()` reuses a compatible running Host. On Linux it looks for the
desktop executable installed by the `.deb` at `/usr/bin/frameviz` when a
display is available. It checks the per-user versioned runtime directory and
also recognizes `frameviz-server` at `/usr/bin`,
`/usr/local/bin`, and `~/.local/bin`. On Windows it checks the FrameViz MSI
and NSIS installer entries and the standard per-user and system-wide
installation directories. See [C++ examples](../examples/cpp/README.md).

On macOS the C++ SDK verifies the bundle identity and executable in
`~/Applications/FrameViz.app` and `/Applications/FrameViz.app`. Before a
cold start, the SDK asks each executable for `--build-info --version`.
Compatibility uses the returned `protocol` major and minor. The `release`
field describes the package. Automatic search skips unverifiable and
incompatible executables. If all checks fail, the error includes their
paths and reasons. A legacy version banner alone cannot establish the
protocol. An explicit `FRAMEVIZ_HOST_PATH` or `FRAMEVIZ_TAURI_APP` takes
precedence and fails directly. Running Hosts still have to pass discovery
and authenticated protocol checks.

Ctrl+C closes the example's views. A Host started by the SDK exits after
the launching process has exited and its last client disconnects. A
manually started Host remains available until closed by its operator.

## Standalone Host and browser

The standalone `frameviz-server` binary serves the bundled Viewer without Tauri, a display server, Node.js, or a source checkout at run time. Both WebSocket and HTTP listeners bind only to `127.0.0.1`. Start it in your normal user account:

```sh
./frameviz-server --ws-port 9527 --http-port 8080
```

With no HTTP port argument it chooses a free port. The original positional WebSocket port (`./frameviz-server 9527`) is still accepted. The URL from `viz.get_viewer_url()` or `viz->getViewerUrl()` includes the WebSocket port and a temporary authentication token in its `#token=...` fragment. Keep the complete link private; the token is not sent as an HTTP query parameter. The current user's discovery file contains both ports so local Python clients can find them automatically. Startup fails if a requested port cannot be bound or the standalone Host cannot write its discovery file.

For a remote machine, keep the default loopback binding and forward **both** ports:

```sh
ssh -N -L 8080:127.0.0.1:8080 -L 9527:127.0.0.1:9527 user@remote-machine
```

Open the SDK's private URL on your local machine. If you choose different local ports, change the URL's HTTP port and `ws_port` query value to the forwarded local ports. No public network listener is enabled. A link without a valid token cannot read the scene or send commands.

To build the standalone executable from source, prepare its embedded Viewer first:

```sh
pnpm install --frozen-lockfile
node scripts/prepare_web_viewer_dist.mjs
cargo build --locked --release --manifest-path packages/frameviz-server/Cargo.toml
```

The executable is `packages/frameviz-server/target/release/frameviz-server`. Copying that single binary is sufficient for the Viewer assets; normal platform runtime-library requirements still apply. Cross-machine SSH and native Ubuntu desktop acceptance remain separate from a local browser test.
