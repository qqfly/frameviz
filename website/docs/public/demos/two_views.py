"""同一个方块，两个相机。运行前安装 frameviz==0.5.2。"""
from contextlib import ExitStack
import frameviz as fv

with ExitStack() as cleanup:
    left = fv.open(reuse_browser=False)
    cleanup.callback(left.close)
    right = fv.open(reuse_browser=False, share_scene=left.scene_id)
    cleanup.callback(right.close)

    box = left.add_box(size=[0.8, 0.6, 0.6], position=[0, 0, 0.3], color="#4682b4")
    left.set_camera_view(eye=[3, -4, 2], target=[0, 0, 0.3])
    right.set_camera_view(eye=[0, 0, 4], target=[0, 0, 0.3], up=[0, 1, 0])

    input("试着只转动左边的相机，然后按 Enter 移动方块。")
    left.set_transform(box, position=[0.7, 0, 0.3])
    input("比较两个视角里的方块，按 Enter 退出。")
