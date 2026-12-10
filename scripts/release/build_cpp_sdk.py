#!/usr/bin/env python3
"""Archive a CMake install prefix and its matching standalone FrameViz Host."""

import argparse
import io
import json
from pathlib import Path
import re
import tarfile

from build_runtime_wheel import standalone_runtime
from runtime_metadata import check_pair


def build(sdk, host, notices, output, revision):
    platform, runtime, (info,) = standalone_runtime(host, notices, revision)
    tag = {'macosx_11_0_arm64': 'macos-arm64', 'linux_x86_64': 'linux-x86_64'}[platform]
    vendor = 'Apple Clang' if tag == 'macos-arm64' else 'GCC with libstdc++'
    if not re.fullmatch(r'[a-f0-9]{40}', revision):
        raise ValueError('Use a full source commit SHA')
    release = info['release']
    config, = sdk.glob('lib*/cmake/frameviz/frameviz-config-version.cmake')
    version = re.search(r'^set\(PACKAGE_VERSION "([0-9.]+)"\)', config.read_text(), re.MULTILINE)
    if not version or not (sdk / 'include/frameviz/viz.hpp').is_file():
        raise ValueError('Expected a complete FrameViz CMake install prefix')
    if not any(sdk.glob('lib*/libframeviz-cpp.a')):
        raise ValueError('Expected an installed static C++ SDK')
    root = Path(__file__).resolve().parents[2]
    protocol = json.loads((root / 'version.json').read_text())['protocol_version']
    check_pair(version[1], protocol, info)
    install_script = (Path(__file__).with_name('install-cpp-runtime.sh')).read_text()
    install_script = install_script.replace('@FRAMEVIZ_RELEASE@', release)
    install_script = install_script.replace('@FRAMEVIZ_HOST_SHA256@', info['sha256'])
    receipt = json.dumps({'release': release, 'protocol': protocol, 'platform': tag,
                          'toolchain': vendor, 'source_revision': revision, 'Host': info}, indent=2) + '\n'

    name = f'FrameViz-{release}-cpp-sdk-{tag}'
    files = {p.relative_to(sdk).as_posix(): p for p in sdk.rglob('*') if p.is_file()}
    additions = {'bin/frameviz-server': runtime.pop('frameviz-server'), **runtime}
    if files.keys() & additions.keys() or {'install-runtime.sh', 'cpp-sdk.json'} & files.keys():
        raise ValueError('Expected a fresh SDK prefix without release packaging files')
    files.update(additions)
    if any(path.is_symlink() for path in files.values()):
        raise ValueError('Expected regular files throughout the SDK prefix')
    output.mkdir(parents=True, exist_ok=True)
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
    args = parser.parse_args()
    try:
        print(build(args.sdk, args.standalone_host, args.standalone_notices, args.output, args.source_revision))
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
