"""同一批坐标，先画 50 个点，再补到 2,000 个，最后只看网格。"""
import frameviz as fv
import numpy as np

v = fv.open()
try:
    v.set_view_config(background="white", show_grid=False, show_axes=False)
    v.set_camera_view(eye=[5, 5, 3], target=[0, 0, 0.3],
                      projection=fv.Orthographic(ortho_height=3.5))
    t = np.linspace(0, 2 * np.pi, 2000, endpoint=False)
    xyz = np.column_stack([2*np.cos(t), 2*np.sin(t), 0.2*np.sin(3*t)])
    rgb = np.column_stack([0.5+0.5*np.cos(t), 0.5+0.5*np.sin(t), np.full_like(t, 200/255)])
    for step in (40, 1):
        cloud = v.add_points(xyz[::step], colors=rgb[::step], size=5)
        input(f"当前有 {len(xyz[::step])} 个点。按 Enter 继续。")
        v.remove(cloud)

    vertices = np.array([[0, 0, 1], [-0.5, -0.5, 0], [0.5, -0.5, 0],
                         [0.5, 0.5, 0], [-0.5, 0.5, 0]])
    faces = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1], [1, 2, 3], [1, 3, 4]])
    v.add_mesh(vertices, faces, position=[-0.65, 0, 0])
    quad = {"counts": [4], "indices": [1, 2, 3, 4]}
    v.add_mesh(vertices, quad, faces_format="poly", position=[0.65, 0, 0], color="orange")
    input("现在只显示两个网格。按 Enter 退出。")
finally:
    v.close()
