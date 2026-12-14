"""Installed C++ SDK lookup, independently controlled release and wire versions."""
import json
import os
from pathlib import Path
import plistlib
import shlex
import subprocess
import sys
import time

import pytest


@pytest.fixture
def find(tmp_path):
    harness = os.environ.get("FRAMEVIZ_CPP_FIND_HOST")
    if not harness:
        pytest.skip("Set FRAMEVIZ_CPP_FIND_HOST to the installed SDK find_host executable")
    env = {k: v for k, v in os.environ.items() if not k.startswith("FRAMEVIZ_")}
    env.update(HOME=str(tmp_path), CFFIXED_USER_HOME=str(tmp_path),
               FRAMEVIZ_HOME=str(tmp_path / "isolated state"))

    def invoke(**changes):
        return subprocess.run([harness], cwd=tmp_path, env=dict(env, **changes),
                              text=True, capture_output=True, timeout=6)

    return invoke


def mock(binary, protocol="0.6.7", *, release="0.5.2", role="desktop",
         raw=None, before="", after=""):
    binary.parent.mkdir(parents=True, exist_ok=True)
    if raw is None:
        raw = json.dumps(dict(role=role, protocol=protocol, release=release))
    binary.write_text(
        '#!/bin/sh\n'
        'echo "$*" >> "$0.calls"\n'
        f'if [ "$*" = --version ]; then echo "FrameViz Host v{release}"; exit 0; fi\n'
        '[ "$*" = "--build-info --version" ] || exit 2\n'
        + before + "\nprintf '%s\\n' " + shlex.quote(raw) + "\n" + after + "\n")
    binary.chmod(0o755)
    return binary


def calls(binary):
    return Path(str(binary) + ".calls").read_text().splitlines()


def selected(result, binary):
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(binary)


def rejected(result, reason):
    assert result.returncode == 1, result.stdout
    assert reason in result.stderr, result.stderr


def source(root, identity):
    (root / "pnpm-workspace.yaml").write_text("packages: []")
    if identity is not None:
        (root / "version.json").write_text(json.dumps(identity))
    return root / "packages/frameviz-host-tauri/src-tauri/target"


@pytest.mark.parametrize("identity", [
    None, {}, {"project_id": "other.frameviz", "protocol_version": "0.6.0"},
    *[{"project_id": "qqfly.frameviz", "protocol_version": v}
      for v in ("0.4.4", "0.6.0", "0.6.7", "0.6.01")],
])
def test_cpp_source_identity(tmp_path, find, identity):
    binary = mock(source(tmp_path, identity) / "debug/frameviz")
    result = find()
    valid = (identity and identity.get("project_id") == "qqfly.frameviz"
             and identity.get("protocol_version") in ("0.6.0", "0.6.7"))
    if sys.platform == "darwin" and result.stdout.startswith("/Applications/FrameViz.app/Contents/MacOS/"):
        return  # A verified system installation takes precedence on macOS.
    selected(result, binary if valid else "NONE")
    if not valid:
        assert not Path(str(binary) + ".calls").exists()


@pytest.mark.parametrize("key", ["FRAMEVIZ_HOST_PATH", "FRAMEVIZ_TAURI_APP"])
def test_explicit_protocol_not_release(tmp_path, find, key):
    path = mock(tmp_path / "local build $x" / "frameviz")
    selected(find(**{key: str(path)}), path)
    assert calls(path) == ["--build-info --version"]


@pytest.mark.parametrize("key", ["FRAMEVIZ_HOST_PATH", "FRAMEVIZ_TAURI_APP"])
@pytest.mark.parametrize("version,direction", [("0.5.2", "older"), ("0.7.1", "newer")])
def test_explicit_never_falls_back(tmp_path, find, key, version, direction):
    target = source(tmp_path, {"project_id": "qqfly.frameviz", "protocol_version": "0.6.0"})
    good = mock(target / "debug/frameviz")
    bad = mock(tmp_path / "old build/frameviz", version, release="0.6.1")
    options = {key: str(bad)}
    if key == "FRAMEVIZ_HOST_PATH":
        options["FRAMEVIZ_TAURI_APP"] = str(good)
    result = find(**options)
    rejected(result, f"Host protocol {version} is {direction}")
    assert key in result.stderr
    assert not Path(str(good) + ".calls").exists()


@pytest.mark.parametrize("payload", [
    '{"role":"desktop","protocol":"0.6.1","release":"invalid"}',
    "FrameViz Host v0.6.0", "", "{", "null", "[]", '{"role":"desktop","release":"0.6.0"}',
    '{"role":"desktop","protocol":"0.6.1"}', '{"protocol":"0.6.1","release":"0.6.0"}',
    '{"role":"desktop","protocol":"0.6.01","release":"0.6.0"}',
    '{"role":"desktop","protocol":6,"release":"0.6.0"}',
    '{"role":"other","protocol":"0.6.1","release":"0.6.0"}',
    '{"role":"standalone","protocol":"0.6.1","release":"0.6.0"}',
    '{"role":"desktop","protocol":"0.4.0","protocol":"0.6.1","release":"0.6.0"}',
    '{"role":"desktop","protocol":"0.6.0","release":"0.6.0"} extra',
])
def test_unverified_executable(tmp_path, find, payload):
    path = mock(tmp_path / "frameviz", release="0.6.0", raw=payload)
    rejected(find(FRAMEVIZ_HOST_PATH=str(path)), "Cannot determine FrameViz Host protocol")
    assert calls(path) == ["--build-info --version"]


@pytest.mark.parametrize("mode", ["timeout", "limit", "exit"])
def test_probe_limits(tmp_path, find, mode):
    statements = {"timeout": 'echo $$ > "$HOME/pid"; exec sleep 20',
                  "limit": "printf '%20000s' ' '", "exit": "exit 9"}
    path = mock(tmp_path / "frameviz", after=statements[mode])
    start = time.monotonic()
    result = find(FRAMEVIZ_HOST_PATH=str(path))
    assert time.monotonic() - start < 5
    rejected(result, {"timeout": "timed out", "limit": "output limit", "exit": "exit"}[mode])
    if mode == "timeout":
        with pytest.raises(ProcessLookupError):
            os.kill(int((tmp_path / "pid").read_text()), 0)


def test_standalone_and_custom_build(tmp_path, find):
    path = mock(tmp_path / "frameviz-server", role="standalone", release="0.5.2-rc.1")
    selected(find(FRAMEVIZ_HOST_PATH=str(path)), path)
    renamed = path.rename(tmp_path / "my own build")
    selected(find(FRAMEVIZ_HOST_PATH=str(renamed)), renamed)
    mock(path, role="desktop")
    rejected(find(FRAMEVIZ_HOST_PATH=str(path)), "role")


def test_skip_stale_and_duplicate_candidates(tmp_path, find):
    target = source(tmp_path, {"project_id": "qqfly.frameviz", "protocol_version": "0.6.0"})
    old = mock(target / "release/frameviz", "0.4.0", release="0.6.0")
    good = mock(target / "debug/frameviz")
    if sys.platform == "darwin":
        bundle = app(tmp_path, release="0.6.0", protocol="0.4.0")
        old.unlink()
        os.link(bundle, old)
        first = bundle
    else:
        first = old
    selected(find(), good)
    assert calls(first) == ["--build-info --version"]
    if first != old:
        assert not Path(str(old) + ".calls").exists()
    assert calls(good) == ["--build-info --version"]
    good.unlink()
    rejected(find(), "Host protocol 0.4.0 is older")


def test_unknown_automatic_protocol(tmp_path, find):
    target = source(tmp_path, {"project_id": "qqfly.frameviz", "protocol_version": "0.6.0"})
    mock(target / "debug/frameviz", raw="FrameViz Host v0.6.1")
    rejected(find(), "Cannot determine FrameViz Host protocol")


def app(root, release="0.5.2", protocol="0.6.7", identifier="dev.qqfly.frameviz.viewer", **options):
    bundle = root / "Applications/FrameViz.app"
    binary = mock(bundle / "Contents/MacOS/FrameViz", protocol, release=release, **options)
    info = dict(CFBundleIdentifier=identifier, CFBundlePackageType="APPL",
                CFBundleExecutable=binary.name, CFBundleShortVersionString=release)
    (bundle / "Contents/Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
    return binary


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS App bundles")
def test_cpp_installed_app_identity_and_version(tmp_path, find):
    binary = app(tmp_path)
    bundle = binary.parents[2]
    selected(find(), binary)
    selected(find(FRAMEVIZ_TAURI_APP=str(bundle)), binary)
    selected(find(FRAMEVIZ_HOST_PATH=str(binary)), binary)
    app(tmp_path, release="0.6.7", protocol="0.4.0")
    rejected(find(), "Host protocol 0.4.0 is older")
    rejected(find(FRAMEVIZ_TAURI_APP=str(bundle)), "Host protocol 0.4.0 is older")
    rejected(find(FRAMEVIZ_HOST_PATH=str(binary)), "Host protocol 0.4.0 is older")
    app(tmp_path, release="0.6.0", role="standalone")
    rejected(find(), "role")
    previous = calls(binary)
    app(tmp_path, release="0.6.0", identifier="org.example.different-app")
    selected(find(), "NONE")
    rejected(find(FRAMEVIZ_TAURI_APP=str(bundle)), "valid FrameViz App")
    rejected(find(FRAMEVIZ_HOST_PATH=str(binary)), "valid FrameViz App")
    assert calls(binary) == previous


@pytest.mark.parametrize("failure", ["discovery", "auth"])
def test_compatible_probe_does_not_override_live_protocol(tmp_path, failure):
    """The probe, discovery record and authenticated reply are independent checks."""
    hello = os.environ.get("FRAMEVIZ_CPP_HELLO_WORLD")
    if not hello:
        pytest.skip("Set FRAMEVIZ_CPP_HELLO_WORLD to the installed SDK example")
    server = tmp_path / "frameviz-server"
    peer = tmp_path / "peer.py"
    peer.write_text("""
import json, os, sys, threading
from pathlib import Path
from websockets.sync.server import serve

def handle(ws):
    assert json.loads(ws.recv(timeout=4)) == {"type": "auth", "token": "fixture"}
    Path("authenticated").touch()
    ws.send(json.dumps(dict(type="auth_resp", ok=True, protocol_version="0.4.8")))
    ws.wait_closed(timeout=5)

with serve(handle, "127.0.0.1", 0) as host:
    port = host.socket.getsockname()[1]
    version = "0.4.8" if os.environ["FAIL_AT"] == "discovery" else "0.6.1"
    Path("new").write_text(json.dumps(dict(pid=os.getpid(), port=port, token="fixture",
        version=version, ws_url=f"ws://127.0.0.1:{port}")))
    Path("new").replace("host.json")
    threading.Thread(target=host.serve_forever, daemon=True).start()
    sys.stdin.buffer.read()  # SDK ownership pipe closes on exit.
""")
    server.write_text(
        '#!/bin/sh\n'
        'if [ "$*" = "--build-info --version" ]; then\n'
        '  touch probed\n'
        '  echo \'{"role":"standalone","protocol":"0.6.1","release":"0.5.2"}\'\n'
        '  exit 0\n'
        'fi\n'
        f'exec {shlex.quote(sys.executable)} {shlex.quote(str(peer))}\n')
    server.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("FRAMEVIZ_")}
    env.update(HOME=str(tmp_path), FRAMEVIZ_HOME=str(tmp_path),
               FRAMEVIZ_HOST_PATH=str(server), FAIL_AT=failure)
    result = subprocess.run([hello], cwd=tmp_path, env=env, input="\n",
                            capture_output=True, text=True, timeout=15)
    rejected(result, "Host protocol 0.4.8 is older")
    assert (tmp_path / "probed").exists()
    assert (tmp_path / "authenticated").exists() == (failure == "auth")
