#!/usr/bin/env python3
"""Add a colocated native runtime to the prebuilt FrameViz SDK wheel."""

import argparse
from email.parser import Parser
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import struct
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from packaging.utils import parse_wheel_filename
from packaging.version import Version
from wheel.wheelfile import WheelFile

from linux_abi import audit_arm_wheel, native_host
from runtime_metadata import archive_runtime, build_info, check_pair, file_hash, sdk_protocol, sha256


def mac_runtime(app, revision):
    if app.name != 'FrameViz.app':
        raise ValueError('Expected the packaged FrameViz.app')
    with (app / 'Contents/Info.plist').open('rb') as stream:
        info = plistlib.load(stream)
    executable = info.get('CFBundleExecutable')
    if info.get('CFBundleIdentifier') != 'dev.qqfly.frameviz.viewer' or executable != 'frameviz':
        raise ValueError('The App must declare the FrameViz bundle identifier and executable')
    binary = app / 'Contents/MacOS' / executable
    if not os.access(binary, os.X_OK):
        raise ValueError('Expected an executable FrameViz App binary')
    with binary.open('rb') as stream:
        if stream.read(8) != struct.pack('<II', 0xfeedfacf, 0x0100000c):
            raise ValueError('Expected an Apple Silicon Mach-O executable')
    if info.get('LSMinimumSystemVersion') != '11.0':
        raise ValueError('Expected macOS 11.0 as the App deployment baseline')
    # Keep the bundle's paths and contents intact so codesign can verify the
    # App after pip installation. Wheel installers do not preserve symlinks.
    files = {}
    for path in sorted(app.rglob('*')):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f'The App has a wheel-incompatible file: {path}')
        if path.is_file():
            files[f'FrameViz.app/{path.relative_to(app).as_posix()}'] = path
    desktop = build_info(binary, 'desktop')
    desktop_release = Version(desktop['release'])
    if Version(info['CFBundleShortVersionString']) not in {desktop_release, Version(desktop_release.base_version)}:
        raise ValueError('The App bundle version does not match its desktop executable')
    digest = file_hash(binary)
    receipt = app.parent / 'app-build.json'
    if receipt.exists():
        source = json.loads(receipt.read_text())
        if source['source_revision'] != revision or source['files']['FrameViz.app/Contents/MacOS/frameviz'] != digest:
            raise ValueError('The Apple App does not match its build receipt')
    return 'macosx_11_0_arm64', files, [dict(desktop, sha256=digest, source_revision=revision)]


def linux_runtime(desktop_archive, host, revision):
    if desktop_archive.suffixes[-2:] != ['.tar', '.xz']:
        raise ValueError('Expected a .tar.xz desktop runtime archive')
    with host.open('rb') as stream:
        header = stream.read(20)
    if header[:6] != b'\x7fELF\x02\x01' or header[18:20] != b'\x3e\x00':
        raise ValueError('Expected an x86-64 Linux standalone Host')
    if not os.access(host, os.X_OK):
        raise ValueError('Expected an executable standalone Host')
    manifest = None
    desktop_hash = None
    launcher_hash = None
    with tarfile.open(desktop_archive, mode='r|xz') as archive:
        for member in archive:
            name = member.name.removeprefix('./')
            if name == 'runtime-build.json':
                if manifest is not None or not member.isfile() or member.size > 1024 * 1024:
                    raise ValueError('Invalid runtime-build.json in the Linux AppDir')
                manifest = json.load(archive.extractfile(member))
            elif name == 'bin/frameviz-real':
                if desktop_hash is not None or not member.isfile():
                    raise ValueError('Invalid desktop executable in the Linux AppDir')
                desktop_hash = sha256(archive.extractfile(member))
            elif name == 'bin/frameviz':
                if launcher_hash is not None or not member.isfile():
                    raise ValueError('Invalid launcher in the Linux AppDir')
                launcher_hash = sha256(archive.extractfile(member))
    if not manifest or not desktop_hash or not launcher_hash:
        raise ValueError('The Linux AppDir must contain the launcher, desktop executable and runtime-build.json')
    if manifest['source_revision'] != revision or manifest['launcher_sha256'] != launcher_hash:
        raise ValueError('The Linux AppDir does not match the candidate revision or launcher checksum')
    desktop, standalone = manifest['desktop'], manifest['standalone']
    if desktop['role'] != 'desktop' or desktop['sha256'] != desktop_hash:
        raise ValueError('The Linux AppDir desktop executable does not match its build manifest')
    if standalone['role'] != 'standalone' or standalone['sha256'] != file_hash(host):
        raise ValueError('The standalone Host does not match the Linux AppDir build manifest')
    native = [dict(item, source_revision=revision) for item in (desktop, standalone)]
    return 'linux_x86_64', {'desktop.tar.xz': desktop_archive, 'frameviz-server': host}, native


def check_windows_pe(path, *, dll):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Expected a regular PE file: {path}')
    with path.open('rb') as stream:
        dos = stream.read(64)
        if len(dos) != 64 or dos[:2] != b'MZ':
            raise ValueError(f'Invalid DOS header: {path}')
        stream.seek(struct.unpack_from('<I', dos, 60)[0])
        header = stream.read(26)
        if (len(header) != 26 or header[:6] != b'PE\0\0\x64\x86'
                or header[24:26] != b'\x0b\x02'
                or struct.unpack_from('<H', header, 22)[0] & 0x2002 != (0x2002 if dll else 2)):
            raise ValueError(f'Wrong PE32+ x64 image type: {path}')


def windows_runtime(app, host, notices, revision, *, loader=None, runner=None):
    """Package the two independently runnable x64 executables, never an MSI."""
    files, native = {}, []
    for binary, role, name in ((app, 'desktop', 'frameviz.exe'),
                               (host, 'standalone', 'frameviz-server.exe')):
        if binary.name != name or binary.is_symlink() or not binary.is_file():
            raise ValueError(f'Expected a regular {name}')
        check_windows_pe(binary, dll=False)
        if role == "desktop":
            needs_loader = b"webview2loader.dll\x00" in binary.read_bytes().lower()
            if needs_loader and not loader:
                raise ValueError("This desktop build imports WebView2Loader.dll")
            if loader:
                if loader.name != "WebView2Loader.dll" or loader.resolve().parent != app.resolve().parent:
                    raise ValueError("Expected WebView2Loader.dll next to frameviz.exe")
                check_windows_pe(loader, dll=True)
                files[loader.name] = loader
        info = build_info(binary, role, runner=runner)
        if role == "desktop" and loader:
            info["loader_sha256"] = file_hash(loader)
        files[name] = binary
        native.append(dict(info, sha256=file_hash(binary), source_revision=revision))
    if any(not (notices / key).is_file() for key in ('LICENSE', 'NOTICE', 'runtime-dependencies.json')):
        raise ValueError('Missing Windows runtime license inventory')
    for path in sorted(notices.rglob('*')):
        if path.is_file():
            files['notices/' + path.relative_to(notices).as_posix()] = path
    return 'win_amd64', files, native


def standalone_runtime(host, notices, revision):
    if host.name not in ('frameviz-server', 'frameviz-server.exe') or not os.access(host, os.X_OK):
        raise ValueError('Expected an executable named frameviz-server')
    with host.open('rb') as stream:
        header = stream.read(20)
    if header[:8] == struct.pack('<II', 0xfeedfacf, 0x0100000c):
        platform = 'macosx_11_0_arm64'
    elif header.startswith(b'\x7fELF'):
        platform = native_host(host)
    elif header[:2] == b'MZ':
        check_windows_pe(host, dll=False)
        platform = 'win_amd64'
    else:
        raise ValueError('Expected an macOS arm64, Linux x86-64/arm64 or Windows x64 standalone Host')
    if (platform == 'win_amd64') != (host.name == 'frameviz-server.exe'):
        raise ValueError('Wrong Host filename for this platform')
    if not all((notices / name).is_file() for name in ('LICENSE', 'NOTICE', 'runtime-dependencies.json')):
        raise ValueError('The Host notice directory must include LICENSE, NOTICE and runtime-dependencies.json')
    files = {host.name: host}
    for path in sorted(notices.rglob('*')):
        if path.is_file():
            files[f'notices/{path.relative_to(notices).as_posix()}'] = path
    info = dict(build_info(host, 'standalone'), sha256=file_hash(host), source_revision=revision)
    return platform, files, [info]


def verify_tools(source):
    """The SDK wheel must be self-contained before native binaries are added."""
    page = 'frameviz/tools/index.html'
    for name in ('frameviz/py.typed', page, 'frameviz/tools/__init__.py',
                 'frameviz/tools/_timeline.py', 'frameviz/tools/_page.py',
                 'frameviz/tools/_urdf.py', 'frameviz/tools/_skeleton.py'):
        if source.namelist().count(name) != 1 or (name != 'frameviz/py.typed' and not source.read(name)):
            raise ValueError(f'Invalid SDK member: {name}')
    if source.read(page) != (Path(__file__).resolve().parents[2] / 'packages/frameviz-py' / page).read_bytes():
        raise ValueError('Timeline page does not match this source tree')


def build_wheel(sdk, output, platform, runtime, native, revision, *, source_digest=None):
    if not re.fullmatch(r'[a-f0-9]{40}', revision):
        raise ValueError('Use a full FrameViz source commit SHA')
    if platform.startswith(('linux_', 'manylinux_')):
        expected = native_host(runtime['frameviz-server'])
        if platform == 'linux_aarch64':
            platform = 'manylinux_2_35_aarch64'
        if platform != {'linux_x86_64': 'linux_x86_64',
                        'linux_aarch64': 'manylinux_2_35_aarch64'}[expected]:
            raise ValueError('Host architecture does not match wheel tag')
    with WheelFile(sdk) as source:
        if not sdk.name.startswith('frameviz-') or not sdk.name.endswith('-py3-none-any.whl'):
            raise ValueError('Expected the universal FrameViz SDK wheel')
        dist_info = source.dist_info_path
        name, version, _, _ = parse_wheel_filename(sdk.name)
        sdk_meta = Parser().parsestr(source.read(f'{dist_info}/METADATA').decode('utf-8'))
        if name != 'frameviz' or sdk_meta['Name'].lower() != 'frameviz' or Version(sdk_meta['Version']) != version:
            raise ValueError('SDK metadata does not match its wheel filename')
        wire = sdk_protocol(source.read('frameviz/client.py').decode('utf-8'))
        for item in native:
            check_pair(str(version), wire, item)
        verify_tools(source)
        provenance = {'source_revision': revision, 'platform': platform,
                      'sdk_release': str(version), 'sdk_protocol': wire,
                      'sdk_wheel_sha256': file_hash(sdk), 'runtimes': native}

        if source_digest:
            if not re.fullmatch(r'[a-f0-9]{64}', source_digest):
                raise ValueError("Invalid candidate source SHA-256")
            provenance.update(candidate_source_sha256=source_digest, revision_kind="base-commit")

        distribution = sdk.name.removesuffix('-py3-none-any.whl')
        destination = output / f'{distribution}-py3-none-{platform}.whl'
        metadata = Parser().parsestr(source.read(f'{dist_info}/WHEEL').decode('utf-8'))
        if metadata.get_all('Tag') != ['py3-none-any']:
            raise ValueError('Unexpected SDK wheel tags')
        metadata.replace_header('Root-Is-Purelib', 'false')
        metadata.replace_header('Tag', f'py3-none-{platform}')
        if any(name.startswith('frameviz/_binaries/') for name in source.namelist()):
            raise ValueError('The source wheel already contains a runtime')
        for path in runtime.values():
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValueError(f'Expected a regular runtime file: {path}')
        output.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output) as directory:
            staged = Path(directory) / destination.name
            replaced = {f'{dist_info}/WHEEL', source.record_path,
                        f'{source.record_path}.jws', f'{source.record_path}.p7s'}
            arm_archive = None
            if platform == 'manylinux_2_35_aarch64':
                key = 'linux-arm64-standalone'
                if 'frameviz/runtime-assets.json' in source.namelist():
                    raise ValueError('Build ARM64 from the unstamped SDK wheel')
                arm_archive = Path(directory) / f'FrameViz-{version}-{key}.tar.xz'
                archive_runtime(arm_archive, runtime)
                host, = native
                asset = dict(host, binary_sha256=host['sha256'], sha256=file_hash(arm_archive),
                             size=arm_archive.stat().st_size)
                manifest = dict(release=str(version), source_revision=revision, assets={key: asset})
            with WheelFile(staged, 'w') as wheel:
                if arm_archive:
                    wheel.writestr('frameviz/runtime-assets.json', json.dumps(manifest, indent=2))
                for entry in source.infolist():
                    if entry.filename not in replaced:
                        wheel.writestr(entry, source.read(entry))
                wheel.writestr(f'{dist_info}/WHEEL', metadata.as_bytes())
                for name, path in runtime.items():
                    wheel.write(path, f'frameviz/_binaries/{name}')
                wheel.writestr('frameviz/_binaries/build.json', json.dumps(provenance, indent=2) + '\n')
                if 'desktop.tar.xz' in runtime:
                    wheel.writestr('frameviz/_binaries/desktop.sha256',
                                   file_hash(runtime['desktop.tar.xz']) + '\n')
            if platform == 'manylinux_2_35_aarch64':
                audit_arm_wheel(staged)
                (output / arm_archive.name).hardlink_to(arm_archive)
            destination.hardlink_to(staged)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdk', type=Path)
    parser.add_argument('output', type=Path)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--windows-app', type=Path)
    parser.add_argument('--windows-loader', type=Path)
    parser.add_argument('--windows-runner', type=Path, help='Local PE runner for cross-build probes')
    parser.add_argument('--windows-host', type=Path)
    parser.add_argument('--windows-notices', type=Path)
    inputs.add_argument('--mac-app', type=Path)
    inputs.add_argument('--linux-desktop', type=Path, help='Local Linux candidate AppDir archive')
    inputs.add_argument('--standalone-host', type=Path, help='Package only the Host with its embedded browser Viewer')
    parser.add_argument('--linux-host', type=Path, help='Standalone Host paired with --linux-desktop')
    parser.add_argument('--standalone-notices', type=Path)
    parser.add_argument('--candidate-source-sha256')
    parser.add_argument('--source-revision', required=True, help='Source revision for the SDK build receipt')
    parser.add_argument('--runtime-source-revision', help='Revision in the existing native build receipt, if different')
    args = parser.parse_args()
    try:
        revision = args.runtime_source_revision or args.source_revision
        if not re.fullmatch(r'[a-f0-9]{40}', revision):
            raise ValueError('Use a full runtime source commit SHA')
        if not args.windows_app and (args.windows_host or args.windows_notices or args.windows_runner or args.windows_loader):
            parser.error('Windows runtime options require --windows-app')
        if args.windows_app:
            if not args.windows_host or not args.windows_notices or args.linux_host or args.standalone_notices:
                parser.error('Use --windows-app with --windows-host and --windows-notices')
            platform, files, native = windows_runtime(
                args.windows_app, args.windows_host, args.windows_notices, revision,
                loader=args.windows_loader, runner=args.windows_runner)
        elif args.mac_app:
            if args.linux_host:
                parser.error('--linux-host requires --linux-desktop')
            platform, files, native = mac_runtime(args.mac_app, revision)
        elif args.standalone_host:
            if args.linux_host or not args.standalone_notices:
                parser.error('--standalone-host needs --standalone-notices and does not use --linux-host')
            platform, files, native = standalone_runtime(args.standalone_host, args.standalone_notices, revision)
        elif args.linux_host:
            platform, files, native = linux_runtime(args.linux_desktop, args.linux_host, revision)
        else:
            parser.error('--linux-desktop requires --linux-host')
        print(build_wheel(args.sdk, args.output, platform, files, native, args.source_revision, source_digest=args.candidate_source_sha256))
    except (OSError, KeyError, TypeError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
