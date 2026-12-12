import frameviz as fv

viz = fv.open()
try:
    box = viz.add_box(name="handoff-box", size=[0.5, 0.5, 0.5],
                      position=[0, 0, 0.25], color="#3072cb")
    viz.add_axes(length=0.45)
    viz.set_view_config(show_axes=False, show_grid=True)
    viz.set_camera_view(eye=[2, -3, 1.7], target=[0.5, 0, 0.25])
    input("请在另一个终端运行 move_box，结束后按 Enter。")
    print(viz.get_transform(box, space="world")["position"])
    input("再按一次 Enter 关闭视图。")
finally:
    viz.close()
