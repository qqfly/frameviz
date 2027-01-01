"""Install the native runtime explicitly and discover it without network access."""

from importlib.metadata import PackageNotFoundError, version
import hashlib
from http.client import HTTPException, IncompleteRead
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import urlopen

from ._internal import _get_macos_app_executable
from ._linux_arch import elf_arch, linux_arch
from ._linux_runtime import _unpack
from .client import PROTOCOL_VERSION
from .discovery import get_discovery_path
from .version import host_version_error

_ASSET_MANIFEST = Path(__file__).with_name('runtime-assets.json')
_RELEASES = 'https://github.com/qqfly/frameviz/releases/download'


def _sdk_release():
    try:
        return version('frameviz')
    except PackageNotFoundError:
        return None


def linux_arm64():
    return sys.platform == 'linux' and linux_arch() == 'aarch64'


def _platform_key(role):
    arch = platform.machine().lower()
    if sys.platform == 'darwin' and arch == 'arm64' and role == 'desktop':
        return 'macos-arm64-desktop'
    if sys.platform == 'linux' and linux_arch(arch):
        if linux_arm64() and role != 'standalone':
            return None
        try:
            system = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
        except OSError:
            return None
        if system.get('ID', '').strip('"') == 'ubuntu' and system.get('VERSION_ID', '').strip('"') in ('22.04', '24.04'):
            cpu = 'arm64' if linux_arm64() else 'x86_64'
            return f'linux-{cpu}-{role}'
    return None


def _runtime_root():
    override = os.environ.get('FRAMEVIZ_HOME')
    if override:
        return Path(override).expanduser().absolute() / 'installed-runtimes'
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/FrameViz/Runtime'
    data = os.environ.get('XDG_DATA_HOME')
    base = Path(data).expanduser() if data else Path.home() / '.local/share'
    return base / 'qqfly/frameviz/installed-runtimes'


def _asset(role):
    key = _platform_key(role)
    if key is None or not _ASSET_MANIFEST.exists():
        return None
    try:
        manifest = json.loads(_ASSET_MANIFEST.read_text(encoding='utf-8'))
        entry = manifest['assets'][key]
        release = manifest['release']
        if (release != _sdk_release() or not re.fullmatch(r'[a-zA-Z0-9.+!-]+', release)
                or not re.fullmatch(r'[a-f0-9]{64}', entry['sha256'])
                or type(entry['size']) is not int or entry['size'] <= 0
                or host_version_error(entry['protocol'], PROTOCOL_VERSION)):
            raise ValueError('invalid release, archive checksum, size or protocol')
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RuntimeError(f'Invalid FrameViz runtime manifest. Reinstall the SDK. {error}') from error
    return release, key, entry


def has_release_manifest():
    return _ASSET_MANIFEST.is_file()


def can_install(role):
    """Return whether this SDK has release assets for this platform and role."""
    return has_release_manifest() and _platform_key(role) is not None


def _binary(path):
    if path.suffix == '.app':
        return _get_macos_app_executable(path)
    return path if path.is_file() and os.access(path, os.X_OK) else None


def _read_build_info(binary):
    """Read the structured metadata, including for an incompatible runtime."""
    if sys.platform == 'linux' and binary.is_file():
        with binary.open('rb') as stream:
            header = stream.read(64)
        if header.startswith(b'\x7fELF'):
            try:
                arch = elf_arch(header)
            except ValueError as error:
                raise RuntimeError(f'Invalid Linux runtime {binary}: {error}') from error
            if arch != linux_arch():
                raise RuntimeError(f'Cannot run {arch} Host on Linux {linux_arch()}: {binary}')
    try:
        result = subprocess.run([binary, '--build-info', '--version'], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, check=True, timeout=10,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        info = json.loads(result.stdout)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f'Timed out reading FrameViz runtime build information from {binary}.') from error
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return info if isinstance(info, dict) else None


def _probe(binary):
    info = _read_build_info(binary)
    if not info or info.get('role') not in ('desktop', 'standalone') or not isinstance(info.get('release'), str):
        raise ValueError(f'Could not verify FrameViz runtime {binary}. Missing or invalid build information.')
    if error := host_version_error(info.get('protocol'), PROTOCOL_VERSION):
        raise ValueError(f'Could not verify FrameViz runtime {binary}. {error}')
    return info


def _registration(role):
    # Explicit local builds belong to this SDK installation or source checkout.
    scope = f'{_ASSET_MANIFEST.resolve().parent}\n{_sdk_release() or PROTOCOL_VERSION}'
    identity = hashlib.sha256(os.fsencode(scope)).hexdigest()
    return _runtime_root() / 'local' / identity / f'{role}.json'


def _registered(role):
    record = _registration(role)
    try:
        path = Path(json.loads(record.read_text(encoding='utf-8'))['path'])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError(f'Cannot read the registered FrameViz runtime. Run python -m frameviz install-host --path again. {error}') from error
    binary = _binary(path)
    if binary is None:
        return None
    if _probe(binary)['role'] != role:
        raise RuntimeError(f'The registered FrameViz runtime has changed roles. Register {binary} again.')
    return binary


def _register(path):
    binary = _binary(path)
    if binary is None:
        raise ValueError(f'Expected a FrameViz executable or .app at {path}')
    role = _probe(binary)['role']
    record = _registration(role)
    record.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=record.parent) as stage:
        staged = Path(stage) / record.name
        staged.write_text(json.dumps({'path': str(path)}) + '\n', encoding='utf-8')
        staged.replace(record)
    return binary


def _destination(asset):
    release, key, entry = asset
    return _runtime_root() / release / f"{key}-{entry['sha256']}"


def _shared_standalone_path(release):
    discovery = get_discovery_path()
    if discovery is None or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-(?:alpha|beta|rc|dev)\.[0-9]+)?', release or ''):
        return None
    return discovery.parent / 'runtimes' / release / 'frameviz-server'


def share_bundled_standalone(binary):
    """Make the verified wheel Host available to later C++ processes."""
    receipt = binary.with_name('build.json')
    if not receipt.is_file():
        return binary
    try:
        source = json.loads(receipt.read_text(encoding='utf-8'))
        release = source['sdk_release']
        runtime, = (item for item in source['runtimes'] if item['role'] == 'standalone')
        expected = runtime['sha256']
        if (release != _sdk_release()
                or not re.fullmatch(r'[a-f0-9]{64}', expected)):
            raise ValueError('invalid release or checksum')
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RuntimeError(f'Invalid bundled FrameViz Host receipt: {receipt}. Reinstall FrameViz.') from error
    # Use the same SemVer directory as install-runtime.sh and the C++ build.
    target = _shared_standalone_path(runtime.get('release', release) if linux_arm64() else release)
    if target is None:
        return binary

    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def matches(path):
        if path.is_symlink() or not path.is_file() or not os.access(path, os.X_OK):
            return False
        with path.open('rb') as stream:
            return hashlib.sha256(stream.read()).hexdigest() == expected

    if not matches(target):
        with TemporaryDirectory(dir=target.parent) as stage:
            staged = Path(stage) / binary.name
            shutil.copy2(binary, staged)
            if not matches(staged):
                raise RuntimeError(f'Bundled FrameViz Host failed SHA-256 verification: {binary}. Reinstall FrameViz.')
            try:
                os.link(staged, target)
            except FileExistsError:
                if not matches(target):
                    raise RuntimeError(f'Existing FrameViz runtime does not match this wheel: {target}')
    return target.resolve()


def _archive_app(directory, key):
    if key.startswith('macos-'):
        return directory / 'FrameViz.app'
    return directory / ('frameviz-server' if key.endswith('-standalone') else 'bin/frameviz')


def installed_runtimes(role):
    """Yield available registered and cached runtimes in priority order."""
    if binary := _registered(role):
        yield binary, 'registered local runtime'
    if (asset := _asset(role)) and (binary := _binary(_archive_app(_destination(asset), asset[1]))):
        yield binary, 'cached release archive'
    if role == 'standalone' and (path := _shared_standalone_path(_sdk_release())):
        if not path.is_symlink() and (binary := _binary(path)):
            yield binary, 'shared standalone runtime'


def _download_url(asset):
    release, key, _ = asset
    name = f'FrameViz-{release}-{key}.tar.xz'
    return f'{_RELEASES}/v{quote(release, safe="")}/{quote(name, safe="")}'


def _copy_verified(source, target, entry, *, progress=False):
    size = 0
    total = entry['size']
    next_percent = 10
    digest = hashlib.sha256()
    with target.open('xb') as stream:
        while True:
            try:
                block = source.read(1024 * 1024)
            except IncompleteRead as error:
                received = size + len(error.partial)
                raise ValueError(f'FrameViz runtime download ended early (got {received} of {total} bytes)') from error
            if not block:
                break
            size += len(block)
            if size > total:
                raise ValueError(f'FrameViz runtime archive exceeds its expected size (got {size} of {total} bytes)')
            stream.write(block)
            digest.update(block)
            percent = 100 * size // total
            if progress and next_percent <= percent < 100:
                print(f'  {percent}% ({size / 2**20:.1f}/{total / 2**20:.1f} MiB)', file=sys.stderr, flush=True)
                next_percent = (percent // 10 + 1) * 10
    if size != total:
        subject = 'download ended early' if progress else 'archive is incomplete'
        raise ValueError(f'FrameViz runtime {subject} (got {size} of {total} bytes)')
    if digest.hexdigest() != entry['sha256']:
        raise ValueError(f'FrameViz runtime archive SHA-256 does not match the SDK manifest ({total} bytes)')
    if progress:
        print('  100% (archive verified)', file=sys.stderr, flush=True)


def _verify_mac_app(app, source):
    if source is not None:
        attribute = subprocess.run(['/usr/bin/xattr', '-px', 'com.apple.quarantine', source],
                                   capture_output=True, text=True, timeout=10)
        if attribute.returncode == 0:
            subprocess.run(['/usr/bin/xattr', '-wx', 'com.apple.quarantine', attribute.stdout, app],
                           check=True, timeout=10)
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', app], check=True, timeout=20)


def _install_asset(asset, path):
    release, key, entry = asset
    destination = _destination(asset)
    destination.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with TemporaryDirectory(prefix='.install-', dir=destination.parent) as directory:
        directory = Path(directory)
        archive = directory / 'runtime.tar.xz'
        if path is not None:
            with path.open('rb') as source:
                _copy_verified(source, archive, entry)
        else:
            url = _download_url(asset)
            print(f"Downloading FrameViz {release} runtime ({entry['size'] / 2**20:.1f} MiB)", file=sys.stderr, flush=True)
            try:
                with urlopen(url, timeout=30) as source:
                    _copy_verified(source, archive, entry, progress=True)
            except (OSError, HTTPException, ValueError) as error:
                raise RuntimeError(f'Could not download FrameViz runtime from {url}: {error}') from error
        if binary := _binary(_archive_app(destination, key)):
            return binary
        stage = directory / 'contents'
        stage.mkdir()
        _unpack(archive, stage)
        app = _archive_app(stage, key)
        if not (binary := _binary(app)):
            raise ValueError(f'FrameViz runtime archive does not contain {app.relative_to(stage)}')
        if key.startswith('macos-'):
            _verify_mac_app(app, path)
        info = _probe(binary)
        if (info['role'] != key.rsplit('-', 1)[-1] or info['release'] != entry['release']
                or info['protocol'] != entry['protocol']):
            raise ValueError('FrameViz runtime build info does not match the SDK manifest')
        try:
            stage.rename(destination)
        except OSError:
            if not _binary(_archive_app(destination, key)):
                raise
        return _binary(_archive_app(destination, key))


def install_host(path=None):
    """Install the matching runtime once, or register a local build by path.

    Pass a matching release archive to install offline. Existing compatible
    installations are reused when no path is supplied. This never starts a Host.
    """
    from . import host

    role = 'desktop' if host._desktop_available() and not linux_arm64() else 'standalone'
    if path is not None:
        path = Path(path).expanduser().resolve()
        if not path.name.endswith('.tar.xz'):
            return _register(path)
    else:
        prefer_browser = role == 'standalone'
        use_exact_release = (role == 'desktop' and has_release_manifest()
                             and not (os.environ.get('FRAMEVIZ_HOST_PATH') or os.environ.get('FRAMEVIZ_TAURI_APP')))
        if runtime := host._find_host_runtime(
            prefer_browser=prefer_browser, native_only=not prefer_browser,
            required_release=_sdk_release() if use_exact_release else None,
        ):
            return runtime.path
    if not has_release_manifest():
        raise RuntimeError('This SDK has no release runtime manifest. Build FrameViz from this source tree or register a local build with python -m frameviz install-host --path. See docs/INSTALLATION.md.')
    if not (asset := _asset(role)):
        raise RuntimeError('No downloadable FrameViz runtime for this platform. See docs/INSTALLATION.md for supported platforms and local builds.')
    try:
        return _install_asset(asset, path)
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        raise RuntimeError(f'FrameViz runtime installation failed. {error}') from error


def runtime_info():
    """Describe the local startup selection without starting a service."""
    from . import host

    desktop = host._desktop_available() and not linux_arm64()
    role = 'desktop' if desktop else 'standalone'
    lines = [f'SDK: {_sdk_release() or "source checkout"}', f'Target: {role}']
    if desktop:
        runtime, warning = host._automatic_desktop_runtime()
        if warning:
            lines.append(f'Default Viewer: browser. {warning} {host._desktop_install_command()}')
            runtime = host._find_host_runtime(prefer_browser=True)
    else:
        runtime = host._find_host_runtime(prefer_browser=True)
    if runtime and runtime.path.name.lower() in ('frameviz-server', 'frameviz-server.exe'):
        lines[1] = 'Target: standalone'
    if not runtime:
        lines.append('Runtime: not installed')
        if asset := _asset(role):
            lines.extend(['Source: GitHub Release', f'Download: {_download_url(asset)}'])
        else:
            lines.append(host._installation_hint())
        return '\n'.join(lines)

    lines.extend([f'Runtime: {runtime.path}', f'Source: {runtime.source}'])
    lines.extend([f'Release: {runtime.release or "unknown"}', f'Protocol: {runtime.protocol or "unknown"}'])
    return '\n'.join(lines)
