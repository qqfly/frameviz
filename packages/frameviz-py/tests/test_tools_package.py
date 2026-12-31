"""Verify the public import boundary in a clean interpreter, without starting a Host."""
from pathlib import Path
import subprocess
import sys

import frameviz


def test_one_install_lazy_tools():
    code = """
import sys
from importlib.resources import files
import frameviz as fv
assert not any(k == 'frameviz.tools' or k.startswith('frameviz.tools.') for k in sys.modules)
from frameviz import tools as ft
assert ft is fv.tools
assert callable(ft.Timeline) and callable(ft.skeleton) and callable(ft.urdf)
assert files(ft).joinpath('index.html').read_bytes().count(b'id="next"') == 1
assert files(fv).joinpath('py.typed').is_file()
"""
    subprocess.run([sys.executable, "-B", "-c", code], check=True,
                   cwd=Path(frameviz.__file__).resolve().parents[1])
