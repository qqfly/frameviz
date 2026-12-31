"""Replay joint angles (rad). Inspect peak speed #50 and the stopped tool #100."""
from pathlib import Path
import numpy as np
from frameviz import tools as ft

data = Path(__file__).resolve().parents[1]/"data"
samples = np.loadtxt(data/"arm_motion.csv", delimiter=",", skiprows=1)
t, q, dq = samples[:, 0], samples[:, 1:3], samples[:, 3:]
names = ["shoulder", "elbow"]

tl = ft.Timeline(t)
tl.viz.set_environment("minimal")
tl.viz.set_view_config(show_axes=False, scene_tree="hidden")
arm = ft.urdf(tl.viz, data/"two_link.urdf")
tl.viz.add_axes(parent=arm.links["tool0"], length=.08, radius=.002)


def fit_once(event):
    if event["ready"]:
        unsubscribe()
        tl.viz.reset_camera()


unsubscribe = tl.viz.on_viewer_status(fit_once)
tl.joints(arm, q, names=names)
tl.curve("关节速度", dq, labels=names, unit="rad/s")
tl.event("峰值", index=50)
tl.event("停止", index=100)
tl.show()
