from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple, Optional, Tuple
from urllib.parse import urlparse

from . import _host_install
from .client import DEFAULT_WS_URL, PROTOCOL_VERSION
from .discovery import read_discovery_file, get_discovery_path
from .version import host_version_error, parse_version
from .exceptions import ProtocolError
from ._internal import (
    _get_repo_root,
    _get_macos_app_executable,
    _get_tauri_app_candidates,
    _get_tauri_exec_candidates,
    _get_appimage_candidates,
    _get_ws_port_from_url,
    _maybe_auto_start_ws,
    _resolve_ws_url,
    _sdk_host_stdio,
    _should_auto_start_ws,
    _wait_for_ws_ready,
    _pid_is_running,
    _is_port_open,
)

# Track the host process started by this module.
_started_host_proc: Optional[subprocess.Popen] = None
_started_host_we_own: bool = False
_started_host_log_path: Optional[Path] = None
_RUNTIME_DIRECTORY = Path(__file__).resolve().parent / "_binaries"


def _parse_host_port(url: str) -> Tuple[str, int]:
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 9527
    return host, port


def _desktop_available() -> bool:
    return not sys.platform.startswith('linux') or bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))


def _source_sdk(repo_root):
    return (sys.platform in ('darwin', 'linux') and repo_root is not None
            and Path(__file__).resolve().is_relative_to(repo_root / 'packages/frameviz-py'))


def _installation_hint() -> str:
    role = 'desktop' if _desktop_available() else 'standalone'
    if _host_install.can_install(role):
        return 'No compatible local FrameViz runtime was found. Run python -m frameviz install-host, then retry.'
    if sys.platform in ('darwin', 'linux') and _source_sdk(_get_repo_root()):
        return ('Build the FrameViz runtime from this checkout or run python -m frameviz install-host --path '
                'with your local build. See docs/INSTALLATION.md.')
    if sys.platform.startswith('win'):
        return (
            "Get the compatible Windows FrameViz App from the project maintainer. "
            "In the current PowerShell session, point to the installed executable, for example "
            "$env:FRAMEVIZ_TAURI_APP = 'C:\\path\\to\\FrameViz\\frameviz.exe'. "
            "A Python wheel alone is not the runtime. "
            "See the Windows trial instructions at "
            "https://github.com/qqfly/frameviz/blob/task/7.6-release-candidate/docs/INSTALLATION.md#windows-x64-trial"
        )
    if sys.platform == 'darwin':
        command="open ./FrameViz*.dmg, then copy FrameViz.app to /Applications"
    elif sys.platform.startswith('linux'):
        command="sudo apt install ./FrameViz*.deb, or install the standalone frameviz-server in ~/.local/bin"
    else:
        command="build the FrameViz runtime from source for this platform"
    return f"Install the FrameViz runtime: {command}. A Python wheel alone is not the runtime. See docs/INSTALLATION.md (https://github.com/qqfly/frameviz/blob/main/docs/INSTALLATION.md)."


def _executable(path: Path) -> Optional[Path]:
    if sys.platform == 'darwin' and path.suffix == '.app':
        return _get_macos_app_executable(path)
    return path if path.is_file() and os.access(path,os.X_OK) else None


def _legacy_release(path: Path, binary: Path) -> Optional[str]:
    """Read the old release string for hosts without structured build info."""
    if path.suffix == ".app":
        try:
            with (path / "Contents/Info.plist").open("rb") as source:
                version = plistlib.load(source).get("CFBundleShortVersionString")
            return version if parse_version(version) else None
        except (OSError, ValueError, AttributeError):
            return None
    try:
        result = subprocess.run([str(binary), "--version"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=2, check=False)
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None
    prefix = "FrameViz Host v"
    output = result.stdout.strip()
    version = output[len(prefix):] if output.startswith(prefix) else None
    return version if result.returncode == 0 and parse_version(version) else None


def _standalone_candidates(repo_root: Optional[Path]) -> list[Path]:
    paths = [Path("/usr/bin/frameviz-server"), Path("/usr/local/bin/frameviz-server"),
             Path.home() / ".local/bin/frameviz-server"]
    if repo_root:
        paths.extend(repo_root / f"packages/frameviz-server/target/{profile}/frameviz-server"
                     for profile in ("release", "debug"))
    return paths


def _bundled_runtime(*, native: bool) -> Optional[Path]:
    if not native and sys.platform in ("darwin", "linux"):
        return _RUNTIME_DIRECTORY / "frameviz-server"
    if native and sys.platform == "darwin":
        return _RUNTIME_DIRECTORY / "FrameViz.app"
    if sys.platform.startswith("linux"):
        from ._linux_runtime import prepare_desktop_runtime
        return prepare_desktop_runtime(_RUNTIME_DIRECTORY)
    return None


def _bundled_protocol(*, native: bool) -> Optional[str]:
    receipt = _RUNTIME_DIRECTORY / "build.json"
    if not receipt.exists():
        return None
    try:
        role = "desktop" if native else "standalone"
        matches = [item for item in json.loads(receipt.read_text())["runtimes"]
                   if item["role"] == role]
        if len(matches) == 1 and parse_version(matches[0]["protocol"]):
            return matches[0]["protocol"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise RuntimeError(f"Invalid FrameViz wheel build receipt: {receipt}. Reinstall the matching wheel.")


def find_host_executable(prefer_browser: bool = False, *, native_only: bool = False) -> Optional[Path]:
    runtime = _find_host_runtime(prefer_browser, native_only=native_only)
    return runtime.path if runtime else None


class _HostRuntime(NamedTuple):
    path: Path
    source: str
    release: Optional[str] = None
    protocol: Optional[str] = None


def _inspect_runtime(path: Path, binary: Path, source: str, *, legacy_protocol: Optional[str] = None) -> _HostRuntime:
    info = _host_install._read_build_info(binary)
    if info is not None:
        release = info.get("release")
        protocol = info.get("protocol")
        error = host_version_error(protocol, PROTOCOL_VERSION)
        if error:
            raise ProtocolError(f"{source} ({path}): {error}", code="ERR_PROTOCOL_VERSION")
        return _HostRuntime(binary, source, release if isinstance(release, str) else None, protocol)

    release = _legacy_release(path, binary)
    version_hint = legacy_protocol or release
    if version_hint and (error := host_version_error(version_hint, PROTOCOL_VERSION)):
        raise ProtocolError(f"{source} ({path}): {error}", code="ERR_PROTOCOL_VERSION")
    return _HostRuntime(binary, source, release, legacy_protocol)


def _bundled_candidate(native: bool) -> Optional[_HostRuntime]:
    bundled = _bundled_runtime(native=native)
    if bundled is None or not bundled.exists():
        return None
    binary = _executable(bundled)
    if binary is None:
        raise RuntimeError(f"Incomplete FrameViz runtime in the Python wheel: {bundled}. Reinstall the matching wheel.")
    receipt_protocol = _bundled_protocol(native=native)
    if receipt_protocol and (error := host_version_error(receipt_protocol, PROTOCOL_VERSION)):
        raise ProtocolError(f"{bundled}: {error}", code="ERR_PROTOCOL_VERSION")
    runtime = _inspect_runtime(bundled, binary, 'bundled with SDK', legacy_protocol=receipt_protocol)
    if runtime.release is None and runtime.protocol is None:
        raise RuntimeError(f"Cannot determine the bundled FrameViz runtime version: {bundled}. Reinstall the matching wheel.")
    return runtime


def _matches_release(runtime: _HostRuntime, release: Optional[str]) -> bool:
    if release is None:
        return True
    if runtime.release is None:
        return False
    # The release tool stamps SemVer in Cargo and PEP 440 in Python.
    base, dash, suffix = runtime.release.partition('-')
    if dash and (parts := re.fullmatch(r'(alpha|beta|rc|dev)\.(\d+)', suffix)):
        label, serial = parts.groups()
        base += {'alpha': 'a', 'beta': 'b', 'rc': 'rc', 'dev': '.dev'}[label] + serial
        return base == release
    return runtime.release == release


def _managed_candidate(native: bool, required_release: Optional[str] = None) -> Optional[_HostRuntime]:
    for binary, source in _host_install.installed_runtimes('desktop' if native else 'standalone'):
        runtime = _inspect_runtime(binary, binary, source)
        if _matches_release(runtime, required_release):
            return runtime
    if (runtime := _bundled_candidate(native)) and _matches_release(runtime, required_release):
        return runtime
    return None


def _find_host_runtime(
    prefer_browser: bool = False, *, native_only: bool = False, required_release: Optional[str] = None,
) -> Optional[_HostRuntime]:
    for key in ("FRAMEVIZ_HOST_PATH", "FRAMEVIZ_TAURI_APP"):
        if not (configured := os.environ.get(key)):
            continue
        path = Path(configured).expanduser()
        binary = _executable(path)
        if binary is None:
            raise RuntimeError(f"{key} is not an executable FrameViz runtime: {path}. {_installation_hint()}")
        runtime = _inspect_runtime(path, binary, key)
        if not (native_only and binary.name == "frameviz-server") and _matches_release(runtime, required_release):
            return runtime
        return None

    desktop = _desktop_available()
    # Prefer this environment's binaries for cold starts. Compatibility with
    # an already running endpoint is decided before discovery reaches here.
    for native in (False, True) if prefer_browser else (True, False):
        if (native and not desktop) or (not native and (native_only or (desktop and not prefer_browser))):
            continue
        if runtime := _managed_candidate(native, required_release):
            return runtime
    repo_root = None if _host_install.has_release_manifest() else _get_repo_root()
    gui = _get_tauri_app_candidates(repo_root) + _get_tauri_exec_candidates(repo_root) + _get_appimage_candidates(repo_root)
    server = [] if native_only else _standalone_candidates(repo_root)
    if prefer_browser and not desktop:
        gui = []
    candidates = server + gui if prefer_browser else gui + server
    unknown = None
    first_error = None
    # An editable SDK uses its own checkout. Preserve discovery of installed
    # runtimes for normal SDKs and manual source fallbacks for legacy wheels.
    for source in (True,) if _source_sdk(repo_root) else (False, True):
        for path in candidates:
            is_source = repo_root is not None and path.is_relative_to(repo_root)
            if is_source != source or (binary := _executable(path)) is None:
                continue
            try:
                runtime = _inspect_runtime(path, binary, 'source build' if is_source else 'system installation')
            except (ProtocolError, RuntimeError) as error:
                first_error = first_error or error
                continue
            if not _matches_release(runtime, required_release):
                continue
            if runtime.release is None and runtime.protocol is None:
                unknown = unknown or runtime
            else:
                return runtime
    if unknown is not None:
        return unknown
    if desktop and not native_only and not prefer_browser:
        if runtime := _managed_candidate(False, required_release):
            return runtime
    if first_error and not native_only:
        raise first_error
    return None


def _desktop_install_command() -> str:
    if _host_install.can_install('desktop'):
        return 'Run `python -m frameviz install-host`.'
    if sys.platform == 'darwin':
        example = '"/Applications/FrameViz.app"'
    elif sys.platform.startswith('win'):
        example = '"C:\\path\\to\\frameviz.exe"'
    else:
        example = '/usr/bin/frameviz'
    return (f'Install the matching desktop App from https://github.com/qqfly/frameviz/releases '
            f'or build it locally, then run `python -m frameviz install-host --path {example}`.')


def _automatic_desktop_runtime() -> Tuple[Optional[_HostRuntime], Optional[str]]:
    release = _host_install._sdk_release()
    runtime = _find_host_runtime(native_only=True, required_release=release)
    if runtime:
        return runtime, None
    found = _find_host_runtime(native_only=True) if release else None
    if found and found.release:
        return None, f'FrameViz desktop App {found.release} differs from Python SDK {release}.'
    if found:
        return None, f'Cannot verify the desktop App version for FrameViz Python SDK {release}.'
    return None, f'No compatible desktop App found for FrameViz Python SDK {release or "(source checkout)"}.'


def _launch_executable(path: Path, args: list[str]) -> subprocess.Popen:
    """Start the exact executable, recording private diagnostics for failures."""
    global _started_host_log_path
    if sys.platform == "darwin" and path.suffix == ".app":
        binary=_get_macos_app_executable(path)
        if binary is None:raise RuntimeError(f"Incomplete FrameViz application: {path}")
        path=binary
    options=dict(**_sdk_host_stdio(), start_new_session=os.name == 'posix')
    target=os.environ.get('FRAMEVIZ_WS_SERVER_LOG','').strip()
    if target.lower() in ('inherit','stdout','stderr'):
        _started_host_log_path=None
        return subprocess.Popen([str(path),*args],**options)
    state=get_discovery_path()
    directory=Path(os.environ['FRAMEVIZ_LOG_DIR']).expanduser() if os.environ.get('FRAMEVIZ_LOG_DIR') else (state.parent if state else Path.home()/'.local/share/qqfly/frameviz')
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    logfile=Path(target).expanduser() if target else directory/f'startup-{os.getpid()}-{time.time_ns()}.log'
    flags=os.O_WRONLY|os.O_CREAT|(os.O_APPEND if target else os.O_EXCL)
    descriptor=os.open(logfile,flags,0o600)
    _started_host_log_path=logfile
    with os.fdopen(descriptor,'w') as stream:
        return subprocess.Popen([str(path),*args],stdout=stream,stderr=stream,**options)


def is_host_running(ws_url: str = DEFAULT_WS_URL, timeout: float = 0.2) -> bool:
    resolved = _resolve_ws_url(ws_url, allow_discovery=True)
    host, port = _parse_host_port(resolved)
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def start_host(
    ws_url: str = DEFAULT_WS_URL,
    timeout: float = 10.0,
    ws_port: Optional[int] = None,
    headless: bool = False,
    prefer_browser: bool = False,
    runtime_path: Optional[Path] = None,
) -> str:
    global _started_host_proc, _started_host_we_own
    resolved = _resolve_ws_url(ws_url, allow_discovery=True)
    if ws_port is None:
        ws_port = _get_ws_port_from_url(resolved)
    args = ["--ws-port", str(ws_port)]
    if headless:
        args.append("--headless")

    path = runtime_path or find_host_executable(prefer_browser=prefer_browser)
    if path:
        if path == _RUNTIME_DIRECTORY / "frameviz-server":
            path = _host_install.share_bundled_standalone(path)
        proc = _launch_executable(path, args)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline and proc.poll() is None:
            info=read_discovery_file()
            if info and info.get('pid')==proc.pid:
                error=host_version_error(info.get('version'),PROTOCOL_VERSION)
                if error:
                    proc.terminate();proc.wait(timeout=2)
                    raise ProtocolError(error,code='ERR_PROTOCOL_VERSION')
                port=info.get('port')
                if isinstance(port,int) and _is_port_open('127.0.0.1',port) and (not headless or info.get('viewer_url')):
                    _started_host_proc=proc
                    _started_host_we_own=True
                    return info.get('ws_url') or f'ws://127.0.0.1:{port}'
            time.sleep(.025)
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    proc.kill()
                except OSError:
                    pass
        from ._internal import _read_ws_log_tail
        tail=_read_ws_log_tail(str(_started_host_log_path)) if _started_host_log_path else None
        diagnostic=f" Startup log: {_started_host_log_path}. {tail or ''}" if _started_host_log_path else ''
        raise RuntimeError(f"FrameViz runtime did not become ready (exit={proc.poll()}).{diagnostic}")

    if not os.environ.get('FRAMEVIZ_WS_SERVER_CMD'):
        raise RuntimeError(_installation_hint())
    ok, reason, new_url = _maybe_auto_start_ws(resolved, timeout)
    if not ok:
        detail = reason or "auto-start failed"
        raise RuntimeError(f"Failed to start FrameViz runtime: {detail}. {_installation_hint()}")
    return new_url or resolved


def stop_host() -> None:
    """Explicitly stop the Host started by this module, including for its other clients."""
    global _started_host_proc, _started_host_we_own
    proc = _started_host_proc
    if proc is None or not _started_host_we_own:
        return
    _started_host_proc = None
    _started_host_we_own = False
    if proc.poll() is not None:
        return  # Already exited
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        try:
            proc.kill()
        except OSError:
            pass
    finally:
        if proc.stdin is not None:
            proc.stdin.close()


def ensure_host_running(ws_url: str = DEFAULT_WS_URL, timeout: float = 10.0) -> str:
    if not _should_auto_start_ws():
        raise RuntimeError("auto-start disabled (FRAMEVIZ_AUTO_START_WS=0)")
    if is_host_running(ws_url):
        return _resolve_ws_url(ws_url, allow_discovery=True)
    return start_host(ws_url, timeout=timeout)
