import frameviz as fv

viz = fv.open()
try:
    viz.add_box(size=[1, 0.4, 0.6], color="orange")
    viz.set_view("top")
    print(viz.get_camera_pose())
    print(viz.get_camera_controls())
    print(viz.get_view_config())
    input("Orbit the view, then press Enter. ")
finally:
    viz.close()
