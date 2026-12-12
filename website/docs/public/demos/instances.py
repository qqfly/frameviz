"""用一个句柄同时更新 512 个方块的高度和颜色。"""
import frameviz as fv
import numpy as np

x, y = np.meshgrid(np.arange(32), np.arange(16))
x, y = (x.ravel()-15.5)/5, (y.ravel()-7.5)/5


def wave(phase):
    z = 0.64 * np.sin(1.65*x + 1.3*y + phase)
    h = (z / 0.64 + 1) / 2
    rgb = np.column_stack([0.05 + 0.95*h**3, 0.35 + 0.36*h, 0.92 - 0.85*h])
    return np.column_stack([x, y, z]), rgb


v = fv.open()
try:
    v.set_view_config(show_axes=False, show_grid=False, background="white")
    v.set_camera_view(eye=[1.9, -7, 4.7], target=[0, 0, 0],
                      projection=fv.Orthographic(ortho_height=5.6))
    xyz, rgb = wave(0)
    boxes = v.add_instances("box", xyz, size=[0.17, 0.17, 0.17], colors=rgb)
    input("按 Enter 一次更新所有方块。")
    xyz, rgb = wave(np.pi)
    v.update_instances(boxes, positions=xyz, colors=rgb)
    input("高处和低处的方块交换了高度和颜色。按 Enter 退出。")
finally:
    v.close()
