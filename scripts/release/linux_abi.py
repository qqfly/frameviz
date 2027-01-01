"""Checks for Linux release inputs, before running the Host or archiving the SDK."""
from pathlib import Path
import re
import runpy
import subprocess
import sys

_arch = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                           'packages/frameviz-py/frameviz/_linux_arch.py'))
elf_arch = _arch['elf_arch']
linux_arch = _arch['linux_arch']


def native_host(path):
    with path.open('rb') as stream:
        arch = elf_arch(stream.read(64))
    if sys.platform != 'linux' or arch != linux_arch():
        raise ValueError(f'Build on native Linux {arch}, not {sys.platform}/{linux_arch()}')
    return 'linux_' + arch


def verify_archive(path, expected):
    """Read each real member. GNU long-name offsets (/123) are objects too."""
    count = 0
    size = path.stat().st_size
    with path.open('rb') as stream:
        if stream.read(8) != b'!<arch>\n':
            raise ValueError(f'Not a self-contained ar archive: {path}')
        while stream.tell() < size:
            header = stream.read(60)
            if len(header) != 60 or header[58:] != b'`\n':
                raise ValueError(f'Malformed ar header: {path}')
            length = int(header[48:58])
            end = stream.tell() + length + length % 2
            if length < 0 or end > size:
                raise ValueError(f'Truncated ar member: {path}')
            if header[:16].strip() not in (b'/', b'//', b'/SYM64/'):
                if length < 64 or elf_arch(stream.read(64), relocatable=True) != expected:
                    raise ValueError(f'Expected only {expected} objects in {path}')
                count += 1
            stream.seek(end)
    if not count:
        raise ValueError(f'Empty static library: {path}')
    return count


def audit_arm_wheel(path):
    """Do not infer manylinux compatibility from the builder's distro."""
    result = subprocess.run(['auditwheel', 'show', str(path)], capture_output=True, text=True)
    print(result.stdout, file=sys.stderr)
    print(result.stderr, file=sys.stderr)
    match = re.search(r'following platform tag:\s*"manylinux_2_(\d+)_aarch64"', result.stdout)
    if result.returncode or not match or int(match[1]) > 35:
        raise ValueError('Expected auditwheel compatibility with manylinux_2_35_aarch64 or older')
