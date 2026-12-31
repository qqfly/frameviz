"""Compare hand height with shoulder pitch at a fixed pelvis."""
from pathlib import Path
import runpy
import sys
import numpy as np
import frameviz as fv
from frameviz import tools as ft

data = Path(__file__).resolve().parents[1]/"data"
check = sys.argv[1:2] == ["--check"]
if check:
    sys.argv.pop(1)
lesson = runpy.run_path(str(data/"prepare.py"))
path = lesson["model"]("g1")
samples = lesson["recording"](data/"g1.csv")
if samples.dtype.names[-1] != "hand_z_m" or not np.isfinite(samples["hand_z_m"]).all():
    raise ValueError("Expected finite hand_z_m last")
names = list(samples.dtype.names[1:-1])
q = np.column_stack([samples[name] for name in names])
tl = ft.Timeline(samples["time_s"], layout="side")
tl.viz.set_performance_mode("quality")
tl.viz.set_environment("studio")
tl.viz.set_view_config(show_axes=False, scene_tree="hidden", show_orientation_axis=False)
tl.viz.set_ground(z=-.77948)  # calibrated once in this fixed-pelvis recording
tl.viz.set_camera_view(eye=[2.73, 1.1325, .63], target=[.03, -.0675, -.05],
                       projection=fv.Orthographic(ortho_height=1.8))
robot = ft.urdf(tl.viz, path)
# Optional import check only. Playback uses the recorded height without SDK queries.
if check:
    try:
        for i, row in enumerate(q):
            robot.set_joints(row, names=names)
            z = tl.viz.get_transform(robot.links["right_rubber_hand"], "world")["position"][2]
            if abs(z - samples["hand_z_m"][i]) > 1e-5:
                sys.exit(f"Sample #{i} hand_z_m={samples['hand_z_m'][i]:.9f}, FK={z:.9f} m")
        print(f"Verified {len(q)} hand_z_m rows")
    finally:
        tl.close()
    sys.exit()
# Optional teaching palette. Delete this block to retain URDF colours.
dark = {"pelvis", "logo_link", "head_link"}
dark.update(side+"_"+part for side in ("left", "right")
            for part in ("hip_pitch_link", "ankle_roll_link", "rubber_hand"))
feet = []
for obj in tl.viz.list_objects():
    link, suffix = obj["name"][:-7], obj["name"][-7:]
    if suffix != " visual":
        continue
    if link.endswith("ankle_roll_link"):
        feet.append(obj["handle"])
    tl.viz.set_color(obj["handle"], [.01370, .02956, .04817] if link in dark else [.63076, .68669, .71569])
tl.viz.set_environment("studio", projections=feet)

# The marker follows the link origin, not the fingertip.
hand = robot.links["right_rubber_hand"]
tl.viz.add_sphere(.032, parent=hand, color=[1, .14, .01], name="右手测点")
tip = [.022, -.116, -.036]
tl.viz.add_lines(np.array([[0, 0, 0], tip]), parent=hand, color=[1, .14, .01])
tl.joints(robot, q, names=names)
rise = 1000 * (samples["hand_z_m"] - samples["hand_z_m"][0])
tl.curve("右手测点上升（记录）", rise, unit="mm")
tl.curve("右肩俯仰", samples["right_shoulder_pitch_joint"], unit="rad")
tl.event("最高点", index=int(rise.argmax()))
tl.show()
