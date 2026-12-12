"""用两个独立相机看同一条轨迹。运行前安装 frameviz==0.5.2 和 numpy。"""
from contextlib import ExitStack
import frameviz as fv
import numpy as np


def main():
    with ExitStack() as cleanup:
        side = fv.open(title="Side", reuse_browser=False)
        cleanup.callback(side.close)
        top = fv.open(title="Top", reuse_browser=False,
                      share_scene=side.scene_id)
        cleanup.callback(top.close)

        for view in (side, top):
            view.set_view_config(show_axes=False, show_grid=True, background="white",
                                 grid_color="#abbdce", grid_sub_color="#c7dcf3")
        lens = fv.Orthographic(ortho_height=2.25)
        side.set_camera_view(eye=[2.4, -4, 2.5], target=[0.8, 0.52, 0.45],
                             projection=lens)
        top.set_camera_view(eye=[0.8, 0.52, 5], target=[0.8, 0.52, 0],
                            up=[0, 1, 0], projection=lens)

        def curve(position):
            t = np.linspace(0, 1, 96)
            xyz = t[:, None] * np.asarray(position)
            xyz[:, 2] += 0.3 * np.sin(np.pi * t)
            return xyz

        end = [1, 1, 0.5]
        goal = side.add_axes(length=0.45, position=end, name="Goal")
        path = side.add_instances("sphere", curve(end), params={"radius": 0.04},
                                  color="#0f766e", name="Trajectory")

        def moved(event):
            if event.get("handle") == goal:
                pos = event["world_transform"]["position"]
                side.update_instances(path, positions=curve(pos))

        side.on_transform(moved)
        side.attach_gizmo(goal, mask=7, size=0.6)
        input("将两个视图并排，拖动斜视图的终点。按 Enter 退出。")


if __name__ == "__main__":
    main()
