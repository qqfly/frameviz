"""The two tracks share a clock and a world frame. Peak error is 160 mm at #40."""
import sys
import numpy as np
from frameviz import tools as ft

t = np.linspace(0, 1, 81)
lift = 4*t*(1-t)
plan = np.column_stack((2*t - 1, 0.25*np.sin(2*np.pi*t), 0.2 + 0.25*lift))
measured = plan.copy()
measured[:, 2] += (-0.16 if "--negative" in sys.argv else 0.16)*lift**4

tl = ft.Timeline(t)
tl.viz.set_environment("minimal")
tl.viz.set_view_config(show_axes=False, scene_tree="hidden")
tl.viz.set_camera_view(eye=[0.65, -3.4, 1.25], target=[0, 0, 0.37])
tl.points("规划", plan)
tl.points("测量", measured)
difference = 1000 * (measured[:, 2] - plan[:, 2])
tl.curve("高度误差 Δz · 测量 − 规划", difference, unit="mm")
tl.event("峰值", index=int(np.argmax(np.abs(difference))))
tl.show()
