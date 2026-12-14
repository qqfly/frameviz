"""Moderator-only generator for a paired, synthetic, local Inspect trial."""
import argparse
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import runpy
import secrets
import tempfile
from unittest.mock import patch

import frameviz as fv
from frameviz.exceptions import FrameVizError
from test_standalone_viewer import ROOT, standalone_runtime

DEMO = runpy.run_path(str(ROOT / 'examples/python/07_debugging/retain_failure.py'))

TASK = """# 追查一次测量超差

三个工位 A、B、C 各测量三个标记，按工位局部坐标比较。所有坐标单位为米。传感器标称位姿与工位重合。蓝球是标称位置，橙色方块是测量值。每个工位的标记 0、1、2 依次位于 (-.14, -.09, .06)、(.14, -.09, .06)、(0, .14, .06)。单点欧氏距离误差超过 10 mm 即拒收该帧。下一帧程序已恢复。

已知只有一处输入发生变化。可能是传感器相对工位的平移，也可能是传感器坐标系内一个标记的读数。请定位异常帧、工位、层级和受影响的标记，估计在工位局部系中的有符号三轴误差，单位为毫米。说明依据、一个可排除的替代解释、最小修复位置和验证办法。证据不够时请写明不确定项。不要仅凭屏幕左右判断局部方向。

限时 12 分钟。只使用本目录材料和主持人提供的接口，禁止查看生成程序、其他组或答案。不要写入场景或修改输入。记录耗时、查询次数和仍缺少的证据。
"""

READER = '''"""Run in the private trial environment supplied by the moderator."""
from contextlib import closing
import json
import os

import frameviz as fv

if not os.environ.get("FRAMEVIZ_DISCOVERY_PATH"):
    raise SystemExit("Missing trial discovery path. Contact the moderator.")
with closing(fv.connect(view_id=os.environ["TRIAL_VIEW"])) as viz:
    state = viz.get_display_state()
    print(json.dumps(state, indent=2))
    # Use filter_objects(tags=..., root=..., state=state) and
    # relative_pose(handle, reference, state=state) for local analysis.
'''


def key_for(seed):
    # The key comes from application input, independently of rendering and SDK queries.
    sample = DEMO["sample"](42, seed=seed)
    for (label, _, _), mount, measured in zip(DEMO["STATIONS"], sample.mounts, sample.targets):
        for i, (point, nominal) in enumerate(zip(measured, DEMO["TARGETS"])):
            delta = [round(1000*(a+b-c)) for a,b,c in zip(mount, point, nominal)]
            if any(delta):
                group = any(mount)
                return dict(seed=seed, sample=42, station=label, level='sensor' if group else 'reading',
                            indices=[0, 1, 2] if group else [i], offset_mm=delta)
    raise AssertionError("Synthetic input did not create an incident")


def write_packet(out, history, png, seed):
    out.mkdir(parents=True, exist_ok=False)
    for arm in ('A', 'B'):
        folder = out / arm
        folder.mkdir()
        (folder / 'task.md').write_text(TASK, encoding='utf-8')
        (folder / 'events.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in history))
        (folder / 'failure.png').write_bytes(png)
    (out / 'B' / 'read_scene.py').write_text(READER, encoding='utf-8')
    private = out / 'moderator'
    private.mkdir(mode=0o700)
    (private / 'key.json').write_text(json.dumps(key_for(seed), indent=2)+'\n')


@contextmanager
def trial(out, seed):
    with tempfile.TemporaryDirectory(prefix='fv-trial-') as folder, \
            standalone_runtime(Path(folder)) as (_, _, _, record), \
            patch.dict(os.environ, FRAMEVIZ_DISCOVERY_PATH=str(record),
                       FRAMEVIZ_HOME=folder, FRAMEVIZ_AUTO_START_WS='0'):
        for key in ('FRAMEVIZ_HOST', 'FRAMEVIZ_AUTH_TOKEN'):
            os.environ.pop(key, None)
        with closing(fv.open(window_mode=0)) as live, closing(DEMO['LastFailure']()) as recorder:
            history = DEMO['replay'](live, recorder, seed)
            png = recorder.view.screenshot(width=1100, height=680)
            write_packet(out, history, png, seed)
            before = recorder.view.get_display_state()
            try:
                yield record, recorder.view.view_id
            finally:
                try:
                    after = recorder.view.get_display_state()
                    status = 'unchanged' if before == after else 'changed'
                except (FrameVizError, RuntimeError, OSError):
                    status = 'unavailable'
                audit = out / 'moderator' / 'integrity.json'
                audit.write_text(json.dumps({'status': status}) + '\n')
                print('Retained display state at exit', status, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New private output directory')
    parser.add_argument('--seed', type=int, help='For controlled replay only')
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    seed = args.seed if args.seed is not None else secrets.randbits(48)
    with trial(args.output, seed) as (record, view):
        print("Prepared two separate arms in", args.output)
        if not args.prepare_only:
            print("Private B environment for this run only")
            print("FRAMEVIZ_DISCOVERY_PATH=" + str(record))
            print("TRIAL_VIEW=" + view, flush=True)
            input("Press Enter to close both Scenes and the private Host. ")


if __name__ == '__main__':
    main()
