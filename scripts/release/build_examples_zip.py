#!/usr/bin/env python3
"""Package the Python and C++ teaching examples for use outside the source tree."""

import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from export_source import ROOT, export


TOOLS = ('timeline_points', 'timeline_callback', 'trajectory_error', 'urdf_pose', 'robot_replay', 'fr3_gripper', 'g1_reach')
TOOLS_FILES = {
    'examples/tools/data/import_model.py', 'examples/tools/data/prepare.py', 'examples/tools/data/prepare.cmake',
    'examples/tools/data/models.json', 'examples/tools/data/samples.py', 'examples/tools/cpp/lesson.hpp',
    'examples/tools/README.md', 'examples/tools/cases.json', 'examples/tools/cpp/CMakeLists.txt',
    'examples/tools/data/README.md', 'examples/tools/data/two_link.urdf',
    'examples/tools/data/arm_motion.csv', 'examples/tools/data/fr3.csv', 'examples/tools/data/g1.csv',
    *(f'examples/tools/python/{name}.py' for name in TOOLS),
    *(f'examples/tools/cpp/{name}/main.cpp' for name in TOOLS),
}

DOCS = TOOLS_FILES | {
    'data/README.md',
    'data/models/pointcloud/synthetic_cloud.pcd',
    'docs/ENVIRONMENT.md',
    'docs/INSTALLATION.md',
    'docs/UBUNTU_ARM64.md',
    'docs/PYTHON_DISTRIBUTION.md',
    'docs/SCENE_TREE.md',
    'docs/TROUBLESHOOTING.md',
    'examples/DOWNLOAD.md',
    'examples/INVENTORY.md',
    'examples/README.md',
    'packages/frameviz-tools/README.md',
    'packages/frameviz-cpp/README.md',
    'LICENSE',
    'NOTICE',
    'version.json',
}


def included(path):
    return path.as_posix() in DOCS or any(
        path.is_relative_to(directory)
        for directory in ('examples/python', 'examples/cpp', 'THIRD_PARTY_LICENSES')
    )


def default_source_ref():
    if (ROOT / '.git').exists():
        result = subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=ROOT,
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()
    return 'task/7.6-release-candidate'


def stage_examples(directory, source_ref=None):
    source_ref = source_ref or default_source_ref()
    public = json.loads((ROOT / 'version.json').read_text())['release_status'] == 'released'
    export(directory, select=included)
    manifest_path = directory / 'source-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    # Only the examples archive is versioned like the installed Python CLI.
    # The source exporter keeps using the wire protocol version.
    manifest['protocol_version'] = manifest['version']
    project = (ROOT / 'packages/frameviz-py/pyproject.toml').read_text(encoding='utf-8')
    manifest['version'] = re.search(r'^version = "([^"]+)"', project, re.M)[1]
    cases = json.loads((directory / 'examples/tools/cases.json').read_text(encoding='utf-8'))
    expected = ['frameviz==' + manifest['version']]
    if (sorted(c['id'] for c in cases) != sorted(TOOLS) or
            any(c['dependencies'] != expected for c in cases)):
        raise ValueError('Incomplete or mismatched Tools examples')
    paths = manifest['files']
    if not DOCS.issubset(paths):
        raise ValueError(f'Missing example inputs: {sorted(DOCS - paths.keys())}')

    # Keep packaged documentation navigable and send workspace-only links to the repository.
    link = re.compile(r'(\]\()((?:\.\.?/)?[^)\s]+)(\))')
    for name in sorted(paths):
        if not name.endswith('.md'):
            continue

        def resolve(match):
            url = match[2]
            if '://' in url or url.startswith(('#', 'mailto:')):
                return match[0]
            target, separator, anchor = url.partition('#')
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
            if (directory / target).exists():
                return match[0]
            if not (ROOT / target).is_file():
                raise ValueError(f'Broken example documentation link in {name}: {url}')
            if not public and re.fullmatch('[0-9a-f]{40}', source_ref):
                # Private snapshots have no public URL. Show the source-relative location.
                return f'{match[1]}#{match[3]} (`{target}` in source archive)'
            base = f'https://github.com/qqfly/frameviz/blob/{quote(source_ref, safe="/")}/'
            return f'{match[1]}{base}{quote(target)}{separator}{anchor}{match[3]}'

        document = directory / name
        content = link.sub(resolve, document.read_text(encoding='utf-8'))
        document.write_bytes(content.encode('utf-8'))
        paths[name] = hashlib.sha256(document.read_bytes()).hexdigest()

    # Add a root entry while keeping the canonical instructions under examples/.
    start = ("# FrameViz · Python / C++\n\n"
             "[安装 / Install](docs/INSTALLATION.md) · [选例 / Examples](examples/README.md) · "
             "[曲线和机器人 / Timeline and robots](examples/tools/README.md) · "
             "[换数据 / Edit CSV](examples/tools/data/README.md)\n")
    (directory / 'README.md').write_bytes(start.encode('utf-8'))
    paths['README.md'] = hashlib.sha256(start.encode('utf-8')).hexdigest()
    manifest['documentation_ref'] = source_ref
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Path to the new examples ZIP')
    parser.add_argument('--source-ref', help='Git commit for links to unpackaged documentation')
    args = parser.parse_args()
    with TemporaryDirectory(prefix='frameviz-examples-') as temp:
        stage = Path(temp) / 'contents'
        stage_examples(stage, args.source_ref)
        with ZipFile(args.output, 'x', compression=ZIP_DEFLATED) as archive:
            for path in sorted(stage.rglob('*')):
                if path.is_file():
                    entry = ZipInfo(path.relative_to(stage).as_posix())
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    archive.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
    print(args.output)


if __name__ == '__main__':
    main()
