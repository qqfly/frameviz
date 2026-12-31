"""Static URDF preview, without a Timeline. Expected tool0 = (0.3, 0.4, 0) m."""
from math import pi
from pathlib import Path
import sys

import frameviz as fv
from frameviz import tools as ft

mode = fv.WindowMode.Manual if "--no-window" in sys.argv else fv.WindowMode.Browser
viz = fv.open(title="Two links", window_mode=mode)
try:
    viz.set_environment("minimal")
    viz.set_view_config(show_axes=False, scene_tree="hidden")
    arm = ft.urdf(viz, Path(__file__).resolve().parents[1]/"data"/"two_link.urdf")
    arm.set_joints([pi/2, -pi/2], names=["shoulder", "elbow"])
    viz.add_axes(parent=arm.links["tool0"], length=0.08, radius=0.002)
    viz.set_camera_view(eye=[0.55, -0.75, 1.4], target=[0.23, 0.2, 0])
    input("Enter to exit.\n")
finally:
    viz.close()
