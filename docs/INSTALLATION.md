# Installation

## Python and C++ in the 0.5.1 candidate

The platform-specific Python wheels for Apple Silicon macOS and x86-64 Ubuntu include the standalone Host and its browser Viewer. Install the matching candidate wheel, then run `import frameviz as fv; viz = fv.open(); viz.add_box()`. The default prefers a desktop App from the same FrameViz release. If the App is missing or from a different release, Python warns with installation or update instructions and opens the browser. On a headless machine, the default prints a private Viewer link.

- `fv.open(window_mode=0)` leaves window opening to the caller.
- `fv.open(window_mode=1)` opens the browser directly. On a headless machine it prints the Viewer link.
- `fv.open(window_mode=2)` retains the explicit native-first policy and falls back to the browser. It accepts a desktop App with a compatible protocol.

To install the matching desktop App, run `python -m frameviz install-host` with a wheel that lists the release's runtime downloads. With a local candidate or source build, use `python -m frameviz install-host --path PATH` to register the installed App or its executable. Quit any running older App after the update. The released 0.5.0 commands below apply to its universal wheel.

The C++ SDK archives are separate assets of the same release. Unpack the archive for your platform. If you have already run the bundled Python runtime, C++ can start it even after Python has exited. If this is a C++-only setup, run `./install-runtime.sh` once from the extracted directory. It verifies and shares the included Host in the same per-user, versioned location used by Python. A compatible desktop App is also usable. Use the extracted SDK directory as `CMAKE_PREFIX_PATH`, then link against `frameviz::cpp` via `find_package(frameviz CONFIG REQUIRED)`.

## Apple Silicon Mac preview

With Python 3.9 or newer, install the [0.5.0 preview](https://pypi.org/project/frameviz/0.5.0rc1/) from PyPI. The wheel provides both the Python SDK and the signed, notarized desktop App.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install 'frameviz==0.5.0rc1'
.venv/bin/python -c 'import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()'
```

Press Ctrl+C to finish. After installation the App can start offline. Run the [examples from this checkout](../examples/README.md) with the same Python interpreter.

## Python SDK and runtime for the stable release

Apple Silicon macOS and Ubuntu 22.04 or 24.04 x86-64 use the same commands for 0.5.0.

```sh
python -m pip install frameviz
python -m frameviz install-host
```

The installer reuses a compatible runtime or installs the matching signed Mac App, Ubuntu desktop App, or standalone Ubuntu Host if no desktop is available. There is also a Python entry point, `frameviz.install_host()`. This is needed once per runtime version. `fv.open()` reuses the installed runtime and gives a command to run when one is missing. Remote connections use the supplied endpoint without downloading a local runtime.

For offline setup, obtain the official SDK wheel, its Python dependency wheels and the runtime archive for the target platform while online. Install the Python wheels from local files, then run `python -m frameviz install-host --path ./FrameViz-0.5.0-linux-x86_64-desktop.tar.xz` with the archive matching your system and display mode. The SDK verifies the archive against its embedded release manifest. The same manifest binds the version and files used for online installation.

### Inspect runtime selection

```sh
python -m frameviz runtime-info
```

This command shows the local runtime available for startup, with its source, executable path, release and protocol version. Legacy runtimes may report a release only. An incompatible protocol reported by an explicitly selected runtime causes both commands to fail with the path and actual protocol. If a release archive is needed, `runtime-info` shows the exact download URL without starting a Host or downloading anything.

When downloading, `install-host` reports progress on stderr and confirms the archive after size and SHA-256 verification. Download errors include the URL. If the response ends early, the error shows how many bytes arrived and how many were expected.

## Source and standalone installations

To use this checkout's built runtime while developing Python:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ./packages/frameviz-py
```

Prepare the Viewer as shown in [Build from source](../README.md#build-from-source). Build the desktop runtime with `cargo build --locked --manifest-path packages/frameviz-host-tauri/src-tauri/Cargo.toml`, or the headless Host with `cargo build --locked --manifest-path packages/frameviz-server/Cargo.toml`. FrameViz looks for the resulting runtime in this checkout. For a build in another directory, run `python -m frameviz install-host --path /absolute/path/to/frameviz` or pass the path to `FrameViz.app`. This registers the existing path for the current SDK. After moving or replacing a custom build, rerun the command. A source SDK without a release manifest does not select a download by version number.

Standalone DMGs, Ubuntu packages and C++ SDKs are separate downloads. An SDK built locally also works with the installed runtime as documented below.

C++ source installation:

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

On Linux without `DISPLAY` or `WAYLAND_DISPLAY`, the standalone executable is preferred. Its installed locations are `/usr/bin/frameviz-server`, `/usr/local/bin/frameviz-server`, and `~/.local/bin/frameviz-server`; arbitrary `PATH` entries remain excluded. With no display, `fv.open()` prints a private browser link and returns the scene context. With a desktop it prefers Tauri and uses a browser if a window cannot be opened. The Viewer address is read after startup, including automatically assigned ports.

Use `fv.open(window_mode=1)` to force the browser path, including on a desktop where Tauri is installed. This existing public parameter is the browser switch; no additional environment variable is needed. Native window opening is bypassed. `window_mode=0` keeps page opening manual. The SDK leaves externally started runtimes under external management. A runtime started by the SDK stays alive while the launcher or any connected client is active. After launcher exit and the final disconnect, it discards in-memory scenes and exits. Use the runtime and wheel built for the same candidate to get this lifecycle behavior. The standalone SDK wheel requires a matching runtime installation. If the runtime is missing, the error gives platform-specific installation instructions.

Browser links use only the Viewer address advertised for the connected runtime. A missing or mismatched address is an error, rather than a guess at a development server port. Failed view opening releases only the scene/view created by that call. Discovery updates replace a private file atomically; updates and shutdown preserve records owned by another runtime.

Install the FrameViz runtime `.deb` once, then install the Python SDK wheel into each virtual environment that needs it. With a desktop session, the normal entry point is:

```python
import frameviz as fv
viz = fv.open()
viz.add_box()
```

No source checkout or executable-path variable is needed for the standard `.deb` installation. Python checks the known installed executable `/usr/bin/frameviz` before falling back to release/debug binaries in a source tree whose `project_id` and protocol version match this SDK. An installed candidate must be an executable file. SDK startup runs it with `--headless`; opening the scene window uses the existing authenticated control connection, so startup does not display the welcome page.

An explicit `FRAMEVIZ_TAURI_APP` overrides the automatic application search. `frameviz.host.find_host_executable()` also accepts `FRAMEVIZ_HOST_PATH`. Executables with the same name in an arbitrary `PATH` directory are not auto-selected. A missing or non-executable system installation does not prevent the source-build fallback. Wire-protocol compatibility is still checked when connecting.

This describes the discovery contract, not a claim that a particular Ubuntu installation or graphics driver has passed desktop acceptance. Clean Ubuntu 22.04/24.04 `.deb` installation and native-window checks are separate from simulated discovery tests.

Apple Silicon native preview installation, signing status, paired SDKs and source reproduction are documented in [MACOS.md](MACOS.md).

## Windows x64 trial

Install the matching Windows App and use a desktop PowerShell session. The x64 trial needs Microsoft Edge WebView2 Runtime. Open the directory with the prebuilt examples and run `.\hello_world.exe` or `.\scene_slider.exe`. The C++ SDK can start the installed App. Use Ctrl+C in the example's PowerShell to close its Viewer.

For Python, create a virtual environment in the directory with the wheel. When starting the App from Python, point `FRAMEVIZ_TAURI_APP` to the installed executable in this PowerShell session. The trial installer records its directory under the current user's FrameViz registry key.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\frameviz-0.5.0-py3-none-any.whl
$appDir = (Get-Item 'HKCU:\Software\qqfly\FrameViz').GetValue('')
$env:FRAMEVIZ_TAURI_APP = Join-Path $appDir 'frameviz.exe'
.\.venv\Scripts\python.exe -c "import frameviz as fv; viz = fv.open(); viz.add_box(); viz.keep_running()"
```

If you installed into another directory by hand, use that executable path. A running compatible Host can be reused by Python without the variable.

## Installed runtime discovery for C++

`Viz::open()` reuses a compatible running Host. On Linux it looks for the
desktop executable installed by the `.deb` at `/usr/bin/frameviz` when a
display is available. It also recognizes `frameviz-server` at `/usr/bin`,
`/usr/local/bin`, and `~/.local/bin`. On Windows it checks the FrameViz MSI
and NSIS installer entries and the standard per-user and system-wide
installation directories. See [C++ examples](../examples/cpp/README.md).

Ctrl+C closes the example's views. A Host started by the SDK exits after
the launching process has exited and its last client disconnects. A
manually started Host remains available until closed by its operator.

## Standalone Host and browser

The standalone `frameviz-server` binary serves the bundled Viewer without Tauri, a display server, Node.js, or a source checkout at run time. Both WebSocket and HTTP listeners bind only to `127.0.0.1`. Start it in your normal user account:

```sh
./frameviz-server --ws-port 9527 --http-port 8080
```

With no HTTP port argument it chooses a free port. The original positional WebSocket port (`./frameviz-server 9527`) is still accepted. The printed Viewer URL includes the WebSocket port and a temporary authentication token in its `#token=...` fragment. Keep the complete link private; the token is not sent as an HTTP query parameter. The current user's discovery file contains both ports so local Python clients can find them automatically. Startup fails if a requested port cannot be bound or the standalone Host cannot write its discovery file.

For a remote machine, keep the default loopback binding and forward **both** ports:

```sh
ssh -N -L 8080:127.0.0.1:8080 -L 9527:127.0.0.1:9527 user@remote-machine
```

Open the Host's printed URL on your local machine. If you choose different local ports, change the URL's HTTP port and `ws_port` query value to the forwarded local ports. No public network listener is enabled. A link without a valid token cannot read the scene or send commands.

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
