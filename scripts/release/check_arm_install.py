"""Exercise an installed wheel and a separately installed SDK. Run only in an isolated state dir."""
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import frameviz as fv
import numpy as np
from frameviz import host

if 'frameviz.tools' in sys.modules:
    raise RuntimeError("Basic import eagerly loaded Tools")
from frameviz import tools as ft

state = Path(os.environ['FRAMEVIZ_HOME'])
meta = json.loads(Path('moved sdk/cpp-sdk.json').read_text())
assert meta['platform'] == 'linux-arm64' and __debug__


def check_process(expected):
    discovery = json.loads((state/'host.json').read_text())
    exe = Path('/proc')/str(discovery['pid'])/'exe'
    assert exe.samefile(expected), (exe.resolve(), expected)
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == meta['Host']['sha256']
    assert discovery['ws_url'].startswith('ws://127.0.0.1:')
    print('Host verified', expected, 'PID', discovery['pid'])
    return discovery['pid']


def python_sdk():
    mode = fv.WindowMode.Manual
    with closing(fv.open(window_mode=mode)) as viz:
        assert hashlib.sha256((Path(fv.__file__).parent/'_binaries/frameviz-server').read_bytes()).hexdigest() == meta['Host']['sha256']
        pid = check_process(state/'runtimes'/meta['release']/'frameviz-server')
        base = viz.add_box([.1]*3, pos=[1,2,3], name='origin')
        axis = viz.add_axes(parent=base, pos=[0,0,.5])
        points = viz.add_points(np.eye(3, dtype=np.float32), name='cloud')
        assert viz.get_transform(axis, space='world')['position'] == [1,2,3.5]
        viz.set_camera_view(eye=[3,2,1], target=[0,0,0])
        with closing(fv.open(share_scene=viz, window_mode=mode)) as other:
            other.set_camera_view(eye=[-3,2,1], target=[0,0,0])
            assert viz.scene_id == other.scene_id and viz.view_id != other.view_id
            assert viz.get_camera_view()['eye'][0] == 3 and other.get_camera_view()['eye'][0] == -3
            assert any(o['handle'] == points for o in other.list_objects())
        robot = ft.urdf(viz, Path('examples-zip/examples/tools/data/two_link.urdf'))
        robot.set_joints([-math.pi/2, math.pi/2], names=['elbow','shoulder'])
        pos = viz.get_transform(robot.links['tool0'], space='world')['position']
        assert math.dist(pos, [.3,.4,0]) < 1e-5
        bones = ft.skeleton(viz, [('elbow','end'), ('base','elbow')])
        poses = {k: np.eye(4) for k in bones.links}
        poses['elbow'][0,3], poses['end'][0,3] = .4, .7
        bones.set_poses(poses, space='world')
        assert math.isclose(viz.get_transform(bones.links['end'], space='world')['position'][0], .7, abs_tol=1e-6)
        print('World transform, cloud, multi-view cameras, URDF', pos, 'Skeleton OK')
        u = np.arange(101)/100.
        with closing(ft.Timeline(2*u*u)) as tl:
            got = []
            tl.curve('height', 4*u*(1-u))
            tl.on_frame(got.append)
            tl.seek(index=50)
            tl.step(1)
            tl.seek(time=1)
            assert got == [50,51,71]
            assert check_process(state/'runtimes'/meta['release']/'frameviz-server') == pid
            print('Timeline', got)


def cpp_sdk():
    proc = subprocess.Popen(['build/core'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        for line in proc.stdout:
            if line.startswith('READY '):
                break
        else:
            raise RuntimeError('C++ consumer did not start')
        _, view, scene, handle = line.split()
        expected = state/'runtimes'/meta['release']/'frameviz-server'
        pid = check_process(expected)
        with closing(fv.connect(view_id=view)) as attached:
            assert attached.scene_id == scene
            assert attached.get_transform(handle, space='world')['position'] == [0,0,.5]
            attached.set_transform(handle, pos=[1,0,.5])
            assert check_process(expected) == pid
        print('Python attached to C++ scene and updated pose')
    finally:
        print(proc.communicate('\n', timeout=20)[0])
    assert proc.returncode == 0


if __name__ == '__main__':
    try:
        {'python': python_sdk, 'cpp': cpp_sdk}[sys.argv[1]]()
    finally:
        host.stop_host()
