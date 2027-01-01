"""Linux identifiers shared with the release tools. No SDK imports."""
import platform
import struct


def linux_arch(machine=None):
    machine = (platform.machine() if machine is None else machine).lower()
    return {"amd64": "x86_64", "x86_64": "x86_64",
            "aarch64": "aarch64", "arm64": "aarch64"}.get(machine)


def elf_arch(header, *, relocatable=False):
    if len(header) < 64 or header[:7] != b"\x7fELF\x02\x01\x01":
        raise ValueError("Expected a 64-bit little-endian ELF file")
    kind, machine, version = struct.unpack_from("<HHI", header, 16)
    if (kind not in ((1,) if relocatable else (2, 3)) or version != 1
            or struct.unpack_from("<H", header, 52)[0] != 64):
        raise ValueError("Invalid ELF type or header")
    if machine not in (62, 183):
        raise ValueError(f"Unsupported ELF machine {machine}")
    return "aarch64" if machine == 183 else "x86_64"
