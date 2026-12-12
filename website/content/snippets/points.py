import frameviz as fv
import numpy as np

viz = fv.open()
try:
    xyz = np.array([[-0.5, 0, 0], [0, 0, 0], [0.5, 0, 0]], dtype=np.float32)
    viz.add_points(xyz, color="blue", size=16)
    viz.set_pick_config(enabled=True, mode="point", button=0,
                        ctrl_modifier=False, point_threshold=0.1)
    print(viz.get_pick_config())
    viz.on_pick(lambda e: print(e.get("point_index"), e.get("point_world")))
    input("Click a point, then press Enter. ")
    print(viz.get_picked_info())
    viz.clear_pick_highlight()
finally:
    viz.close()
