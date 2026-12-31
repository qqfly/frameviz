"""Scene settings shared by all Views. Only frameviz is required."""
import sys
import frameviz as fv

viz = fv.open(window_mode=fv.WindowMode.Manual)
try:
    if "--compare" in sys.argv:
        viz.add_box(size=[.32, .22, .18], color="#287faa")
        viz.set_camera_view(eye=[.45, -.7, .35], target=[0, 0, 0])
        print(viz.get_viewer_url(), flush=True)
        for preset in ("technical", "studio", "minimal"):
            viz.set_environment(preset)
            input(preset + " - Enter to continue.\n")
        sys.exit()
    viz.add_box(size=[.32, .22, .18], pos=[0, 0, .09], color="#287faa")
    viz.set_environment("studio")
    viz.set_ground(grid_spacing=.1)
    print(viz.get_environment())
    viz.clear_ground()
    assert viz.get_environment()["ground"] is None
finally:
    viz.close()
