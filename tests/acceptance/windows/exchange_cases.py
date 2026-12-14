"""Exercise an external C++ client and an installed wheel on the same private Host."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Thread

import pytest
from test_inspect import lab, eventually, scenes


def send_ctrl_c(pid):
    # The helper attaches only to this test client's new console. A console
    # event is delivered to every member, so verify membership before sending.
    import ctypes
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.FreeConsole()
    if not api.AttachConsole(pid) or not api.SetConsoleCtrlHandler(None, True):
        raise ctypes.WinError(ctypes.get_last_error())
    pids = (ctypes.c_ulong * 4)()
    assert api.GetConsoleProcessList(pids, len(pids)) == 2
    assert set(pids[:2]) == {pid, os.getpid()}
    if not api.GenerateConsoleCtrlEvent(0, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    api.FreeConsole()


@contextmanager
def consumer(mode, *args):
    cmd = [os.environ['FRAMEVIZ_CPP_EXCHANGE'], mode, *args]
    flags = subprocess.CREATE_NEW_CONSOLE if mode == 'interrupt' else 0
    with subprocess.Popen(cmd, creationflags=flags, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding='utf-8') as child:
        try:
            lines = Queue()
            Thread(target=lambda: lines.put(child.stdout.readline()), daemon=True).start()
            header = json.loads(lines.get(timeout=15))
            yield header
            if mode == 'interrupt':
                subprocess.run([sys.executable, '-c',
                                "import runpy, sys; runpy.run_path(sys.argv[1])['send_ctrl_c'](int(sys.argv[2]))",
                                str(Path(__file__).resolve()), str(child.pid)], timeout=10, check=True)
                # Keep stdin open. EOF would exercise a different shutdown path.
                assert child.wait(timeout=12) == 130
                assert 'CTRL_C handled' in child.stdout.read()
            else:
                output, _ = child.communicate(input='finish\n', timeout=12)
                assert child.returncode == 0 and 'readback OK' in output
        finally:
            if child.poll() is None:
                child.kill()


def test_python_owner_cpp_observer(lab):
    owner = lab()
    obj = owner.add_box()
    with consumer('observe', owner.view_id, obj) as record:
        assert record['scene'] == owner.scene_id
        assert owner.get_transform(obj)['position'] == [9, 8, 7]
        owner.set_transform(obj, position=[4, 5, 6])
    assert owner.is_object_alive(obj)
    owner.close()
    eventually(lambda: not scenes(lab))


@pytest.mark.parametrize('mode', ['close', 'exit', 'interrupt'])
def test_cpp_owner_python_survives(lab, mode):
    with consumer(mode) as record:
        scene, view, obj = (record[k] for k in ('scene', 'view', 'handle'))
        watch = lab(view=view)
        assert watch.scene_id == scene and watch.is_object_alive(obj)
        watch.set_transform(obj, position=[4, 5, 6])
        other = lab(share=scene)
        watch.close()
    # A bare process exit preserves its browser-capable View until explicitly
    # retired. Native close intent is tested against WebView2 separately.
    other.set_transform(obj, position=[6, 5, 4])
    assert other.get_transform(obj)['position'] == [6, 5, 4]
    other.close()
    if mode == 'exit':
        assert scenes(lab)[scene] == 1
        lab.cmd('destroy_view', {'view_id': view})
    eventually(lambda: not scenes(lab))
    counts = lab.cmd('get_resource_counts', {})
    assert all(counts[k] == 0 for k in ('views', 'scenes', 'objects', 'buffers', 'buffer_bytes'))
    assert lab().add_box()  # external Host is still usable
