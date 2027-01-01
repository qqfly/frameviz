"""Architecture gates without running any desktop or non-native binary."""
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

import pytest
from frameviz import _host_install, host
from frameviz._linux_arch import elf_arch, linux_arch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/release"))
import linux_abi


def header(machine=183, kind=3):
    data = bytearray(64)
    data[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HHI", data, 16, kind, machine, 1)
    struct.pack_into("<H", data, 52, 64)
    return data


@pytest.mark.parametrize("name,canonical", [
    ("arm64", "aarch64"), ("AARCH64", "aarch64"), ("amd64", "x86_64"),
    ("x86_64", "x86_64"), ("armv7l", None), ("aarch64_be", None)])
def test_alias(name, canonical):
    assert linux_arch(name) == canonical


@pytest.mark.parametrize("arch", ["aarch64", "arm64", "AMD64", "x86_64"])
def test_ubuntu_key(arch, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(_host_install.platform, "machine", lambda: arch)
    monkeypatch.setattr(Path, "read_text", lambda _: 'ID=ubuntu\nVERSION_ID="24.04"\n')
    cpu = "arm64" if linux_arch(arch) == "aarch64" else "x86_64"
    assert _host_install._platform_key("standalone") == f"linux-{cpu}-standalone"
    assert _host_install._platform_key("desktop") == (None if cpu == "arm64" else "linux-x86_64-desktop")


@pytest.mark.parametrize("offset,value", [(4,1),(5,2),(6,0),(16,1),(18,40),(52,0)])
def test_invalid_elf(offset, value):
    data = header()
    data[offset] = value
    with pytest.raises(ValueError):
        elf_arch(data)


def test_mixed_archives(tmp_path):
    lib = tmp_path/"libexample.a"
    def member(machine):
        return b'/23'.ljust(48) + b'64'.ljust(10) + b'`\n' + header(machine, 1)
    lib.write_bytes(b'!<arch>\n' + member(183))
    assert linux_abi.verify_archive(lib, "aarch64") == 1
    lib.write_bytes(lib.read_bytes() + member(62))
    with pytest.raises(ValueError):
        linux_abi.verify_archive(lib, "aarch64")


@pytest.mark.parametrize("arch,other", [("arm64",62), ("x86_64",183)])
def test_wrong_wheel_rejected_before_execution(tmp_path, monkeypatch, arch, other):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(_host_install.platform, "machine", lambda: arch)
    monkeypatch.setattr(host, "_RUNTIME_DIRECTORY", tmp_path)
    binary = tmp_path / 'frameviz-server'
    binary.write_bytes(header(other))
    binary.chmod(0o755)
    with pytest.raises(RuntimeError, match="bundled Linux Host"):
        host._bundled_candidate(False)
    with pytest.raises(ValueError, match="native Linux"):
        linux_abi.native_host(binary)


@pytest.mark.parametrize("report", ["linux_aarch64","manylinux_2_36_aarch64","manylinux_2_35_x86_64",""])
def test_manylinux_floor(monkeypatch, report):
    result = SimpleNamespace(returncode=0, stdout=f'following platform tag: "{report}"', stderr="")
    monkeypatch.setattr(linux_abi.subprocess, "run", lambda *a, **k: result)
    with pytest.raises(ValueError):
        linux_abi.audit_arm_wheel("bad.whl")
