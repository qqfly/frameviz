"""保持观察位置不变，依次切换三种投影。"""
import frameviz as fv

v = fv.open()
try:
    v.set_view_config(show_axes=False, show_grid=False, background="white")
    v.add_box(position=[-1, 0, 0], color="#1879ce")
    v.add_box(position=[1, 2, 0], color="#f48d12")
    v.set_camera_view(eye=[0, -4, 2], target=[0, 1, 0], fov=38)
    input("透视投影。按 Enter 切换到正交投影。")
    v.set_camera_view(projection=fv.Orthographic(ortho_height=2.7))
    input("正交投影。按 Enter 使用示例内参。")
    pinhole = fv.Pinhole(fx=490, fy=490, cx=525, cy=205, image_size=(900, 410))
    v.set_camera_view(projection=pinhole)
    input("针孔投影。主点向右偏移了约 75 像素。按 Enter 退出。")
finally:
    v.close()
