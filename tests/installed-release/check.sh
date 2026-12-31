set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$RUNNER_ENVIRONMENT" = github-hosted
r=$PWD
export BUILD="$RUNNER_TEMP" OUT="$RUNNER_TEMP" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$OUT/logs"
export HOME="$RUNNER_TEMP/clean home" FRAMEVIZ_HOME="$RUNNER_TEMP/frameviz state"
export CFFIXED_USER_HOME="$HOME"
mkdir -p "$HOME/Applications"
cd "$RUNNER_TEMP"
python -m venv venv
export PATH="$PWD/venv/bin:$PATH"
python -m pip install "$r"/packages/*.whl psutil pillow
python -m pip check
python -IBc "import frameviz as fv,sys;assert 'frameviz.tools' not in sys.modules;from frameviz import tools as ft;assert ft.Timeline and ft.urdf and ft.skeleton"
unzip -q "$r"/packages/*examples.zip -d "example files"
mkdir sdk
tar xzf "$r"/packages/*sdk*.tar.gz -C sdk --strip-components=1
cmake -S 'example files/examples/cpp' -B consumer -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PWD/sdk"
cmake --build consumer --target hello_world environment --parallel 3
cmake -S 'example files/examples/tools/cpp' -B tools -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PWD/sdk"
cmake --build tools --parallel 3
hello="$PWD/consumer/bin/01_basic_primitives/hello_world"
if test "$RUNNER_OS" = macOS;then
  test "$(uname -m)" = arm64
  python -m pip install playwright
  python -m playwright install --only-shell chromium
  swiftc "$r/driver/tests/installed-release/macwin.swift" -o "$BUILD/macwin"
  python -m frameviz install-host --path "$r"/packages/*macos-arm64-desktop.tar.xz
  app="$(find "$FRAMEVIZ_HOME" -type d -name FrameViz.app -prune |head -1)"
  codesign --verify --deep --strict "$app"
  xcrun stapler validate "$app"
  spctl --assess --type execute "$app"
  python -u "$r/driver/tests/installed-release/installed.py" mac
  ditto "$app" "$HOME/Applications/FrameViz.app"
  python "$r/product/tests/acceptance/cpp_native_cold.py" "$hello" "$HOME/Applications/FrameViz.app/Contents/MacOS/frameviz"
else
  export XDG_RUNTIME_DIR="$RUNNER_TEMP/xdg"
  mkdir -m 700 "$XDG_RUNTIME_DIR"
  python -u "$r/driver/tests/installed-release/installed.py" standalone
  python -m frameviz install-host --path "$r"/packages/*linux-x86_64-standalone.tar.xz
  xvfb-run -a python -m frameviz install-host --path "$r"/packages/*linux-x86_64-desktop.tar.xz
  xvfb-run -a -s "-screen 0 1280x900x24" python -u "$r/driver/tests/installed-release/installed.py" native
  sudo apt-get install -y "$r"/packages/*.deb
  echo 'f7909e0593c6325f3eee3d090fc02c6e7293eada52d00000cbd6c066087de0f2  /usr/bin/frameviz-server' | sha256sum -c -
  echo '7970ae4147dcffb034564b0e8bae041670505e8ef9689a47a09bb9bb7e9dacc2  sdk/bin/frameviz-server' | sha256sum -c -
  objcopy -O binary --only-section=.text /usr/bin/frameviz-server deb.text
  objcopy -O binary --only-section=.text sdk/bin/frameviz-server sdk.text
  test -s deb.text
  cmp deb.text sdk.text
  xvfb-run -a python -u "$r/product/tests/acceptance/cpp_installed_linux_smoke.py" "$hello" /usr/bin/frameviz
  python -u "$r/product/tests/acceptance/cpp_installed_linux_smoke.py" "$hello" /usr/bin/frameviz-server
fi
python -m pip uninstall -y frameviz
python -IBc "import importlib.util;assert importlib.util.find_spec('frameviz') is None"
