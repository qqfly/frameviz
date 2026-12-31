"""Browser contract checks the resulting SDK transforms and Viewer model status."""
from math import pi
from pathlib import Path
import sys
import numpy as np
from frameviz import tools as ft


def reject(action):
    try:
        action()
    except (ValueError, RuntimeError) as exc:
        print("rejected", exc)
        return
    raise AssertionError("expected rejection")


data = Path(sys.argv[1])
tl = ft.Timeline([0])
v = tl.viz
for name in ("mimic", "cycle", "duplicate", "missing", "bad"):
    reject(lambda: ft.urdf(v, data/f"{name}.urdf"))
arm = ft.urdf(v, data/"two_link.urdf")
for names in (["elbow"], ["elbow", "elbow"], ["unknown", "shoulder"]):
    reject(lambda: arm.set_joints([0]*len(names), names=names))
v.set_transform(arm.links["base"], position=[1, 2, 0], quaternion=[0, 0, 1, 1])
arm.set_joints([-pi/2, pi/2], names=["elbow", "shoulder"])
slide = ft.urdf(v, data/"slide.urdf")
assert slide.preview
slide.set_joints([.3], names=["q"])
ft.urdf(v, data/"mesh.urdf")
sk = ft.skeleton(v, [("mid", "end"), ("root", "mid")])
root = np.array([[0, -1, 0, 2], [1, 0, 0, 1], [0, 0, 1, 0], [0, 0, 0, 1]])
end = np.eye(4)
end[:3, 3] = [2, 1.5, 0]
sample = dict(root=root, mid=root, end=end)
reject(lambda: sk.set_poses(dict(root=root, end=end), space="world"))
sk.set_poses(sample, space="world")
tl.poses(sk, [sample], space="world")
reject(lambda: sk.set_poses(sample, space="world"))
reject(lambda: tl.poses(sk, [sample], space="world"))
tl.seek(index=0)
input("Enter to exit.\n")
tl.close()
