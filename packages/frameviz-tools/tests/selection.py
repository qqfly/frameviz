"""Installed SDK test. Run with a private Host and HOME."""
import json
from pathlib import Path
from frameviz import tools as ft
import numpy as np

cases = json.loads(Path(__file__).with_suffix(".json").read_text())
for case in cases["seek"]:
    t = ft.Timeline(case["t"])
    calls = []
    t.on_frame(calls.append)
    for seconds, expected in case["queries"]:
        t.seek(time=seconds)
        print(seconds, expected, t.index)
        assert t.index == expected
    n = len(calls)
    t.seek(index=t.index)
    assert len(calls) == n
    tree = ft.skeleton(t.viz, [("a", "b")])
    pose = {k: np.eye(4) for k in tree.links}
    count = len(t.viz.list_objects())
    for late in (lambda: t.points("late", [[0, 0, 0]]*len(case["t"])),
                 lambda: t.on_frame(calls.append),
                 lambda: t.poses(tree, [pose]*len(case["t"]), space="world")):
        try:
            late()
        except RuntimeError as error:
            print(error)
        else:
            raise AssertionError("late registration")
    tree.set_poses(pose, space="world")
    assert len(t.viz.list_objects()) == count
    t.close()
