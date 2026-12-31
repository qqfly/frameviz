# Installation

**0.7.0 本机预览 · Private Mac kit** · Apple Silicon, macOS 14+ and CPython 3.14 for the supplied NumPy wheel. Use the matching Host. Keep 0.6 in another environment.

0.7.0 一次安装包含基础绘图、Timeline、URDF 和 Skeleton。发布后只需 `pip install frameviz`。预览阶段请在空目录中核对同批文件和校验表，再按下方安装。即使旧版预览也标为 0.7.0，仍应新建环境。完整发行目录把 `--find-links .` 换成 `--find-links wheelhouse`。

Use a fresh environment and the verified files below for this private preview. The same wheel provides drawing and tools. If you have a complete distribution directory, replace `--find-links .` with `--find-links wheelhouse`. Use the public command only after release.

~~~sh
shasum -a 256 -c SHA256SUMS
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --find-links . frameviz==0.7.0
python -c "import frameviz as fv; from frameviz import tools as ft; print(fv.__version__, ft.Timeline)"
unzip FrameViz-0.7.0-examples.zip -d lessons
~~~

[双语言练习 / Start with a plot](../examples/tools/README.md) · [完整发行目录和 C++ / Complete kit and C++](../docs/CANDIDATE.md)

[0.7.0 本地安装、曲线回放与迁移 · Private kit, Tools and migration](../docs/CANDIDATE.md) · Unreleased. Use the local kit first. Public installation commands apply to released versions only.

[Remote development and sharing](REMOTE.md) · [远程开发与分享](REMOTE.zh-CN.md)

## Python on macOS and Ubuntu

### Published 0.6.0 only

FrameViz 0.6.0 supports Python 3.9 or newer on Apple Silicon macOS and Ubuntu 22.04/24.04 x86-64. Install from [PyPI](https://pypi.org/project/frameviz/0.6.0/) or download the matching platform wheel from [GitHub Releases](https://github.com/qqfly/frameviz/releases/tag/v0.6.0).

When [moving from 0.5](COMPATIBILITY.md#upgrading-to-06), finish your session and quit the old Host before starting the new SDK. Upgrade the desktop App if you use native windows.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install frameviz==0.6.0
.venv/bin/python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

The wheel contains the local Host and browser Viewer. By default, `fv.open()` opens a native window if a desktop App from the same FrameViz release is available. Otherwise it warns with the install or update command and opens the browser. On a headless machine use `viz.get_viewer_url()` privately. Once installed, the wheel can start the browser workflow offline.

| Option | Behavior |
| --- | --- |
| Omit `window_mode` | Prefer a matching desktop App, or open the browser. |
| `window_mode=0` | Create the View without opening a window. |
| `window_mode=1` | Open the browser, or stay manual without a desktop. |
| `window_mode=2` | Try a protocol-compatible desktop App, then fall back to the browser. |

Press Ctrl+C to finish the standalone script. For interactive Python, run `viz.close()` when finished. Remote connections use the supplied endpoint.

### Optional desktop App

On a machine with a desktop session, run the following command, then rerun the quick start.

```sh
.venv/bin/python -m frameviz install-host
```

The installer reuses the matching App when available. Otherwise it gets the macOS or Ubuntu desktop archive from the SDK version's GitHub Release. It checks the size and SHA-256 against the wheel's manifest, then verifies the runtime's release and protocol. The App is installed in a versioned user directory. You can also call `fv.install_host()` from Python.

For offline setup, download the target wheel and its Python dependency wheels in advance. To also install the desktop App offline, download its archive and run `python -m frameviz install-host --path /path/to/archive.tar.xz`. The SDK verifies the same release manifest. Local source builds can be registered separately as described below.

Ubuntu 22.04 and 24.04 desktop tests used containers with virtual displays. Physical GPU and pointer validation is pending for 0.6.0.

### Inspect runtime selection

```sh
python -m frameviz runtime-info
```

This command shows the local runtime available for startup, with its source, executable path, release and protocol version. Legacy runtimes may report a release only. An incompatible protocol reported by an explicitly selected runtime causes both commands to fail with the path and actual protocol. If a release archive is needed, `runtime-info` shows the exact download URL without starting a Host or downloading anything.

When downloading, `install-host` reports progress on stderr and confirms the archive after size and SHA-256 verification. Download errors include the URL. If the response ends early, the error shows how many bytes arrived and how many were expected.

## C++ SDK

For 0.7.0, extract the [single SDK](CANDIDATE.md) for your platform once. Use `find_package(frameviz CONFIG REQUIRED)` and `frameviz::cpp` for basic drawing. For playback request `COMPONENTS timeline` and link `frameviz::timeline`. The other components are `skeleton` and `urdf`. Only URDF needs XML. See the [component examples](../packages/frameviz-tools/README.md).

### Previous release (0.6.0)

From the [matching release](https://github.com/qqfly/frameviz/releases), download `FrameViz-0.6.0-cpp-sdk-macos-arm64.tar.gz` or `FrameViz-0.6.0-cpp-sdk-linux-x86_64.tar.gz`. Check the archive against `SHA256SUMS` before extracting it. It contains the CMake package, headers, libraries and a matching standalone Host.

Run `./install-runtime.sh` from the SDK directory to install its Host for your user. If you already have a compatible FrameViz App or have started the bundled Python Host from the same release, C++ can reuse that runtime. Set `CMAKE_PREFIX_PATH` to the extracted SDK directory and link `frameviz::cpp` via `find_package(frameviz CONFIG REQUIRED)`.

Both languages share `FrameViz-0.6.0-examples.zip` from the same release. See [running the examples](../examples/DOWNLOAD.md).

## Source and standalone installations

To use this checkout's built runtime while developing Python:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ./packages/frameviz-py
```

Prepare the Viewer as shown in [Build from source](../README.md#build-from-source). Build the desktop runtime with `cargo build --locked --manifest-path packages/frameviz-host-tauri/src-tauri/Cargo.toml`, or the headless Host with `cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml`. FrameViz looks for the resulting runtime in this checkout. For a build in another directory, run `python -m frameviz install-host --path /absolute/path/to/frameviz` or pass the path to `FrameViz.app`. This registers the existing path for the current SDK. After moving or replacing a custom build, rerun the command. A source SDK without a release manifest does not select a download by version number.

The GitHub Release also offers an Ubuntu `.deb`. An SDK built locally can use an installed runtime as documented below.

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

`fv.open()` first authenticates a compatible running runtime. Only a missing local service may trigger startup; an incompatible version or a rejected token is reported without launching a replacement. Automatic startup checks known installations and source builds for compatible versions. An older installed App is skipped when a compatible candidate is available. An explicit `FRAMEVIZ_HOST_PATH` or `FRAMEVIZ_TAURI_APP` reports incompatibility for that runtime. Explicit WebSocket targets retain the requested endpoint.

On Linux without `DISPLAY` or `WAYLAND_DISPLAY`, the standalone executable is preferred. Its installed locations are `/usr/bin/frameviz-server`, `/usr/local/bin/frameviz-server`, and `~/.local/bin/frameviz-server`; arbitrary `PATH` entries remain excluded. With no display, `fv.open()` returns the scene context. With a desktop it prefers Tauri and uses a browser if a window cannot be opened. The Viewer address is read after startup, including automatically assigned ports.

The SDK leaves externally started runtimes under external management. A runtime started by the SDK stays alive while its launcher is running or any client is connected. After the launcher exits and the final client disconnects, the runtime discards its in-memory scenes and exits.

Browser links use only the Viewer address advertised for the connected runtime. A missing or mismatched address is an error, rather than a guess at a development server port. Failed view opening releases only the scene/view created by that call. Discovery updates replace a private file atomically; updates and shutdown preserve records owned by another runtime.

If you prefer a system installation, install the FrameViz runtime `.deb` once. Install the Python SDK wheel in each virtual environment that needs it. With a desktop session, the normal entry point is:

```python
import frameviz as fv
viz = fv.open()
viz.add_box()
```

No source checkout or executable-path variable is needed for the standard `.deb` installation. Python checks the known installed executable `/usr/bin/frameviz` before falling back to release/debug binaries in a source tree whose `project_id` and protocol version match this SDK. An installed candidate must be an executable file. SDK startup runs it with `--headless`; opening the scene window uses the existing authenticated control connection, so startup does not display the welcome page.

An explicit `FRAMEVIZ_TAURI_APP` overrides the automatic application search. `frameviz.host.find_host_executable()` also accepts `FRAMEVIZ_HOST_PATH`. Executables with the same name in an arbitrary `PATH` directory are not auto-selected. A missing or non-executable system installation does not prevent the source-build fallback. Wire-protocol compatibility is still checked when connecting.

This describes the discovery contract, not a claim that a particular Ubuntu installation or graphics driver has passed desktop acceptance. Clean Ubuntu 22.04/24.04 `.deb` installation and native-window checks are separate from simulated discovery tests.

Apple Silicon native preview installation, signing status, paired SDKs and source reproduction are documented in [MACOS.md](MACOS.md).

## Windows x64 preview

The planned Windows preview (unverified) requires the native App, WebView2 loader and standalone Host. The Microsoft Edge WebView2 Runtime must be available on the machine. Use a local desktop session with x64 Python. No separate FrameViz MSI or runtime path override is needed for this wheel.

For the **offline test kit**, unzip the full kit, open PowerShell at its root and use standard CPython 3.14 x64 to match the bundled dependency wheels. Finish your old FrameViz sessions first.

```powershell
py -3.14 -m venv .venv
$Py = ".\.venv\Scripts\python.exe"
& $Py -m pip install --no-index --find-links ".\验证\wheelhouse" frameviz==0.7.0
& $Py -m pip check
& $Py -c "import frameviz as fv; v = fv.open(); v.add_box(); v.keep_running()"
```

Expect a standalone FrameViz window. If the desktop environment or runtime is unavailable, record any warning and whether a browser opened. You can request a browser with `fv.open(window_mode=fv.WindowMode.Browser)`. A remote SSH session cannot demonstrate a local desktop launch. [Remote development](REMOTE.md) explains how to keep the Host on the workstation.

The two packaged Vue applications in the test kit use their own Tauri windows and bundled backends. They can run independently of the Python wheel. Keep their model directories beside the executables.

### Earlier 0.6.0 Windows trial

The following steps apply only to the earlier universal wheel and separate trial installer.

Install the matching Windows App and use a desktop PowerShell session. The x64 trial needs Microsoft Edge WebView2 Runtime. Open the directory with the prebuilt examples and run `.\hello_world.exe` or `.\scene_slider.exe`. The C++ SDK can start the installed App. Use Ctrl+C in the example's PowerShell to close its Viewer.

For Python, create a virtual environment in the directory with the wheel. When starting the App from Python, point `FRAMEVIZ_TAURI_APP` to the installed executable in this PowerShell session. The trial installer records its directory under the current user's FrameViz registry key.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\frameviz-0.6.0-py3-none-any.whl
$appDir = (Get-Item 'HKCU:\Software\qqfly\FrameViz').GetValue('')
$env:FRAMEVIZ_TAURI_APP = Join-Path $appDir 'frameviz.exe'
.\.venv\Scripts\python.exe -c "import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()"
```

If you installed into another directory by hand, use that executable path. A running compatible Host can be reused by Python without the variable.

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
cold start, the SDK asks each candidate for `--build-info --version`.
Compatibility uses the returned `protocol` major and minor. The `release`
field describes the package. Automatic search skips unverifiable and
incompatible candidates. If all candidates fail, the error includes their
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


## Ubuntu preview builds

Run **Ubuntu runtime preview** manually for a release candidate. It builds on Ubuntu 22.04 and 24.04 x86_64 separately. Its private Actions artifacts pair the `.deb`, standalone archive, Python wheel, source commit and SHA-256 checksums. The `.deb` installs both `/usr/bin/frameviz` (desktop) and `/usr/bin/frameviz-server` (headless); the standalone archive includes dependency notices and the relevant MPL source. Build locally on the desired Ubuntu baseline with `scripts/release/build-linux-preview.sh /absolute/new/output` after installing the Tauri build dependencies and workspace packages.

For a preview download, install the `.deb` with `sudo apt install ./FrameViz_*.deb`, then install the paired wheel in a virtual environment. For a headless machine, extract the standalone archive and copy `frameviz-server/frameviz-server` to `~/.local/bin/frameviz-server` instead. Keep its notices with the binary when redistributing it. Run the three-line Python example above with no runtime-path configuration.

The workflow verifies dependency installation and automatic SDK startup as a normal user in fresh Ubuntu containers, once with the desktop package and once with only the standalone runtime. This checks packaging and the headless path; a container result does not certify native graphics, a particular GPU, or a second machine. Artifacts are uploaded only after both install checks succeed. Use a 22.04-built artifact for the oldest supported baseline rather than assuming a 24.04 build runs on 22.04. See the [Tauri Debian baseline guidance](https://v2.tauri.app/distribute/debian/).
