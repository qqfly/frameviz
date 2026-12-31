"""Click the peak (#50), step to #51, then type 25 and press Enter."""
from frameviz import tools as ft

u = [i / 100 for i in range(101)]
t = [2*x*x for x in u]
height = [4*x*(1-x) for x in u]
center = [(x, 0, z) for x, z in zip(u, height)]

tl = ft.Timeline(t)
tl.viz.set_environment("minimal")
tl.viz.set_view_config(show_axes=False, scene_tree="hidden")
tl.viz.add_box([1.12, .018, .006], pos=[.5, 0, -.034], color="#8599ad", name="z = -34 mm")
tl.viz.set_camera_view(eye=[0.5, -2.4, 0.5], target=[0.5, 0, 0.5])
tl.points("球心", center, trail=True)
tl.curve("高度", height, unit="m")
tl.show()
