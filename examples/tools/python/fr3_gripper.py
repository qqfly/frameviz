"""Measure finger joint separation at a fixed wrist."""
from pathlib import Path
import runpy
import numpy as np
from frameviz import tools as ft

data = Path(__file__).resolve().parents[1]/"data"
lesson = runpy.run_path(str(data/"prepare.py"))
path = lesson["model"]("fr3")
samples = lesson["recording"](data/"fr3.csv")
names = list(samples.dtype.names[1:])
q = np.column_stack([samples[name] for name in names])
tl = ft.Timeline(samples["time_s"], layout="side")
tl.viz.set_performance_mode("quality")
tl.viz.set_environment("studio")
tl.viz.set_view_config(show_axes=False, scene_tree="hidden", show_orientation_axis=False)
tl.viz.set_camera_view(eye=[1.14, -1.87, 0.83], target=[0.22, 0, 0.39], fov=28)
robot = ft.urdf(tl.viz, path)
tl.joints(robot, q, names=names)
gap = 2000 * samples["fr3_finger_joint1"]  # two opposing translations, m -> mm
closed = int(gap.argmin())
opened = int(np.flatnonzero(gap[:closed+1] == gap[:closed+1].max())[-1])
tl.curve("两指原点间距", gap, unit="mm")
tl.event("闭合前", index=opened)
tl.event("最小间距", index=closed)
tl.show()
