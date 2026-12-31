"""Negative controls for the release assembly gates. No GUI or runtime."""
from pathlib import Path
import sys
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/release"))
from build_cpp_sdk import verify_tools as check_prefix
from build_runtime_wheel import verify_tools as check_wheel


@pytest.mark.parametrize("change", ["missing page", "stale page", "missing module", "valid"])
def test_tools_payload(tmp_path, change):
    package = ROOT / "packages/frameviz-py"
    tools = package / "frameviz/tools"
    with ZipFile(tmp_path / "test.whl", "w") as wheel:
        for path in [tools.parent / "py.typed", *tools.glob("*.py"), tools / "index.html"]:
            if change == "missing module" and path.name == "_urdf.py":
                continue
            if change == "missing page" and path.name == "index.html":
                continue
            data = path.read_bytes()
            if change == "stale page" and path.name == "index.html":
                data += b"stale"
            wheel.writestr(path.relative_to(package).as_posix(), data)
    with ZipFile(tmp_path / "test.whl") as wheel:
        if change == "valid":
            check_wheel(wheel)
        else:
            with pytest.raises(ValueError, match="SDK member|Timeline page"):
                check_wheel(wheel)


def test_cannot_ship_a_core_only_prefix(tmp_path):
    (tmp_path / "lib/cmake/frameviz").mkdir(parents=True)
    with pytest.raises(ValueError, match="Missing SDK component"):
        check_prefix(tmp_path)
