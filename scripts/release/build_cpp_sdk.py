#!/usr/bin/env python3
"""Archive a CMake install prefix and its matching standalone FrameViz Host."""

import argparse
import io
import json
from pathlib import Path
import re
import tarfile
import zipfile

from linux_abi import verify_archive
from build_runtime_wheel import standalone_runtime
from runtime_metadata import check_pair


def verify_tools(sdk, *, windows=False):
    cfg, = sdk.glob('lib*/cmake/frameviz')
    lib = cfg.parent.parent
    required = [sdk/'share/frameviz/TOOLS-NOTICE.txt',
                sdk/'share/frameviz/licenses/cpp-httplib-MIT.txt',
                cfg/'frameviz-config.cmake']
    for name in ('timeline', 'skeleton', 'urdf'):
        required.extend([lib/(f'{name}.lib' if windows else f'lib{name}.a'), sdk/f'include/frameviz/tools/{name}.hpp',
                         cfg/f'frameviz-{name}-targets.cmake',
                         cfg/f'frameviz-{name}-targets-release.cmake'])
    for path in required:
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing SDK component: {path.name}')
    page = Path(__file__).resolve().parents[2] / 'packages/frameviz-py/frameviz/tools/index.html'
    if page.read_text(encoding='utf-8').encode() not in (lib/('timeline.lib' if windows else 'libtimeline.a')).read_bytes():
        raise ValueError('Timeline page does not match this source tree')


def build(sdk, host, notices, output, revision, *, source_digest=None):
    platform, runtime, (info,) = standalone_runtime(host, notices, revision)
    tag = {'macosx_11_0_arm64': 'macos-arm64', 'linux_x86_64': 'linux-x86_64',
           'linux_aarch64': 'linux-arm64', 'win_amd64': 'windows-x64'}[platform]
    vendor = 'Apple Clang' if tag == 'macos-arm64' else 'GCC with libstdc++'
    windows = platform == 'win_amd64'
    if windows:
        vendor = 'MSVC x64 Release'
    if not re.fullmatch(r'[a-f0-9]{40}', revision):
        raise ValueError('Use a full source commit SHA')
    release = info['release']
    config, = sdk.glob('lib*/cmake/frameviz/frameviz-config-version.cmake')
    version = re.search(r'^set\(PACKAGE_VERSION "([0-9.]+)"\)', config.read_text(), re.MULTILINE)
    if not version or not (sdk / 'include/frameviz/viz.hpp').is_file():
        raise ValueError('Expected a complete FrameViz CMake install prefix')
    if not any(sdk.glob('lib*/frameviz-cpp.lib' if windows else 'lib*/libframeviz-cpp.a')):
        raise ValueError('Expected an installed static C++ SDK')
    root = Path(__file__).resolve().parents[2]
    protocol = json.loads((root / 'version.json').read_text())['protocol_version']
    expected = json.loads((root / 'version.json').read_text())['release_version']
    if expected.split('-')[0] != version[1]:
        raise ValueError('CMake version mismatch')
    check_pair(expected, protocol, info)
    verify_tools(sdk, windows=windows)
    if platform.startswith('linux_'):
        archives = sorted(sdk.rglob('*.a'))
        if not any(p.name == 'libixwebsocket.a' for p in archives):
            raise ValueError('Expected bundled IXWebSocket')
        for library in archives:
            verify_archive(library, platform[len('linux_'):])
    install_script = (Path(__file__).with_name('install-cpp-runtime.sh')).read_text()
    install_script = install_script.replace('@FRAMEVIZ_PLATFORM@', tag)
    install_script = install_script.replace('@FRAMEVIZ_RELEASE@', release)
    install_script = install_script.replace('@FRAMEVIZ_HOST_SHA256@', info['sha256'])
    metadata = dict(release=release, protocol=protocol, platform=tag, toolchain=vendor,
                    source_revision=revision, Host=info, components=['cpp', 'timeline', 'skeleton', 'urdf'])
    if source_digest is not None:
        if not re.fullmatch('[a-f0-9]{64}', source_digest):
            raise ValueError('Invalid candidate source SHA-256')
        metadata.update(candidate_source_sha256=source_digest, revision_kind='base-commit')
    receipt = json.dumps(metadata, indent=2) + '\n'

    name = f'FrameViz-{release}-cpp-sdk-{tag}'
    files = {p.relative_to(sdk).as_posix(): p for p in sdk.rglob('*') if p.is_file()}
    additions = {f'bin/{host.name}': runtime.pop(host.name), **runtime}
    if files.keys() & additions.keys() or {'install-runtime.sh', 'cpp-sdk.json'} & files.keys():
        raise ValueError('Expected a fresh SDK prefix without release packaging files')
    files.update(additions)
    if any(path.is_symlink() for path in files.values()):
        raise ValueError('Expected regular files throughout the SDK prefix')
    output.mkdir(parents=True, exist_ok=True)
    if windows:
        destination = output / f'{name}.zip'
        with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for relative, path in sorted(files.items()):
                # Cargo crates may have mtimes before the ZIP epoch.
                archive.writestr(f'{name}/{relative}', path.read_bytes())
            archive.writestr(f'{name}/cpp-sdk.json', receipt)
        return destination
    destination = output / f'{name}.tar.gz'
    with tarfile.open(destination, 'x:gz') as archive:
        for relative, path in sorted(files.items()):
            archive.add(path, arcname=f'{name}/{relative}', recursive=False)
        for relative, content, mode in (('install-runtime.sh', install_script, 0o755),
                                        ('cpp-sdk.json', receipt, 0o644)):
            block = content.encode()
            entry = tarfile.TarInfo(f'{name}/{relative}')
            entry.size, entry.mode = len(block), mode
            archive.addfile(entry, io.BytesIO(block))
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdk', type=Path, help='CMake install prefix')
    parser.add_argument('output', type=Path)
    parser.add_argument('--standalone-host', required=True, type=Path)
    parser.add_argument('--standalone-notices', required=True, type=Path)
    parser.add_argument('--source-revision', required=True)
    parser.add_argument('--candidate-source-sha256')
    args = parser.parse_args()
    try:
        print(build(args.sdk, args.standalone_host, args.standalone_notices, args.output, args.source_revision, source_digest=args.candidate_source_sha256))
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
