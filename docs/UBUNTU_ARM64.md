# Ubuntu ARM64

**FrameViz 0.7.1，协议为 0.7.0。** 在对应 Python 环境执行 `python -m pip install frameviz` 即可安装 Host、Viewer、Timeline、骨架和 URDF。使用系统包管理器安装 `python3-venv`。不需要 ROS、CUDA 或桌面应用。

**FrameViz 0.7.1, protocol 0.7.0.** Ubuntu 22.04 and 24.04, 64-bit little-endian AArch64, glibc 2.35+, Python 3.9+ with compatible dependencies. Install with `python -m pip install frameviz`. Linux ARM64 uses the standalone Host and browser Viewer. Native AppDir, WebKit, Jetson acceleration and 32-bit ARM are outside this package. Python export with `capture` has separate browser requirements. Check the OS on the board. Ubuntu 20.04 and older JetPack images do not meet the baseline. No board-specific validation is implied.

## 一次安装 / One installation

Set `BATCH` to the directory with the [release files](https://github.com/qqfly/frameviz/releases/tag/v0.7.1). Download the ARM64 SDK, wheel, standalone Host, shared examples ZIP and SHA256SUMS. Use the same example version as the installed SDK. Always use a 64-bit Python. Update pip if its supported tag list lacks PEP 600.

```sh
uname -m
getconf GNU_LIBC_VERSION
(cd "$BATCH" && grep -E " (frameviz-.*_aarch64.whl|FrameViz-.*(linux-arm64.*|examples.zip))$" SHA256SUMS | sha256sum -c -)
python3 -m venv fv-env
fv-env/bin/python -m pip install "$BATCH"/frameviz-*-manylinux_2_35_aarch64.whl
fv-env/bin/python -m pip check
fv-env/bin/python -m frameviz runtime-info
fv-env/bin/python -m zipfile -e "$BATCH"/FrameViz-*-examples.zip lessons
fv-env/bin/python lessons/examples/tools/python/urdf_pose.py --no-window
```

```python
import frameviz as fv
from frameviz import tools as ft

viz = fv.open(window_mode=fv.WindowMode.Manual)
viz.add_box(pos=[0, 0, 0.5])
viz.add_axes()
# Retrieve viz.get_viewer_url() privately while the session is alive.
viz.keep_running()
```

For C++, install `build-essential cmake` and `libxml2-dev` for URDF. Core-only `find_package(frameviz CONFIG REQUIRED)` links `frameviz::cpp` without XML. Use CMake 3.18+ and C++17. Use a clean SDK prefix on upgrade. Reconfigure a reused build with the new `frameviz_DIR`, or start a fresh build. C++ and Python can share one matching Host. No Python is needed by the C++ executable.

```sh
mkdir sdk-arm64
tar xzf "$BATCH"/FrameViz-*-cpp-sdk-linux-arm64.tar.gz -C sdk-arm64 --strip-components=1
sdk-arm64/install-runtime.sh
cmake -S lessons/examples/tools/cpp -B arm-build -DCMAKE_PREFIX_PATH="$PWD/sdk-arm64" -DCMAKE_BUILD_TYPE=Release
cmake --build arm-build --target urdf_pose timeline_points
arm-build/bin/urdf_pose --no-window
```

## SSH、三维场景与 Timeline / Remote viewing

在远端进程使用 Manual。普通 Viewer 需要 HTTP 和 WebSocket 两个回环端口。按[远程查看说明](REMOTE.zh-CN.md)转发。需要另开终端检查时，在同一远端账户及发现环境中使用 `fv.list_views()` 和 `fv.connect(view_id=...)`。核对场景后才能改写。不要在日志或聊天里贴私人地址、发现文件或访问令牌。

Timeline adds a third loopback port. On Linux without DISPLAY or WAYLAND_DISPLAY, `tl.show()` can wait for a remote browser. Without a configured receiver, read the private, owner-only link file indicated on stderr on the station. It is removed on normal close. Connect within 120 seconds. When automating, set `FRAMEVIZ_TOOLS_BROWSER` to an executable taking one private URL argument. It must return promptly without opening a browser. The normal 30-second first connection timeout applies to that path. Treat its argument as a credential.

For Timeline keep **all three local port numbers identical to the remote ones**, including the iframe's HTTP and WS ports. Read only `http_port` and `port` from the current Host discovery JSON (`$FRAMEVIZ_DISCOVERY_PATH`, or `host.json` under `$FRAMEVIZ_HOME`, normally `~/.local/share/qqfly/frameviz`). Use the Timeline link's port as T. Set T, H and W on the workstation, then run the following command and open the original Timeline URL privately on that workstation.

```sh
ssh -N -o ExitOnForwardFailure=yes \
  -L "127.0.0.1:$T:127.0.0.1:$T" \
  -L "127.0.0.1:$H:127.0.0.1:$H" \
  -L "127.0.0.1:$W:127.0.0.1:$W" user@station
```

If a port is busy, choose an unused endpoint before starting the session. Never expose the service on all interfaces for this workflow. SSH forwarding leaves the existing sharing policy unchanged.

## Maintainers

Run the manual `linux-arm64.yml` job at the candidate SHA, or follow the same steps on native Ubuntu 22.04 ARM64. Use a fresh prefix, GCC 11, unmodified release dependencies, locked pnpm and Cargo inputs, and the pinned IXWebSocket 11.4.5. The build needs the notice collector's upstream files. Missing license content stops the build.

```sh
pnpm install --frozen-lockfile
python3 -m pip install 'setuptools>=77' wheel build packaging 'auditwheel==6.4.2' twine
bash scripts/release/build-linux-preview.sh "$PWD/../arm-batch" "$(git rev-parse HEAD)"
python3 -m twine check --strict ../arm-batch/*.whl
```

Run `bash scripts/release/verify-linux-arm64.sh "$BATCH" /absolute/new-scratch` on **both** 22.04 and 24.04 against that one batch. Require the same checksums, resolved dependencies, real process identities and C++ readback. Keep the compiler/link logs, inspect symbol versions, test SSH forwarding with a real browser, and verify the new wheel through a clean index installation after publication. The static libraries use the system libstdc++ ABI. Compile consumers on the oldest target. Binaries linked on 24.04 can require newer glibc and libstdc++ than 22.04.

Build the ARM wheel from the unstamped universal SDK intermediate. This emits the standalone archive and embeds its asset receipt. Never submit the universal intermediate to PyPI. Keep the x86 desktop builder separate. Merge per-platform checksums only after verifying every file, resolving the shared examples ZIP to one matching digest, and checking release, protocol, source SHA and license notices. Verify ARM64 machine types in the wheel, Host and every static archive. A newer minimum glibc, unsupported external libraries, architecture mismatch, or a failed consumer blocks the batch. Cross compilation and emulation alone do not qualify it.
