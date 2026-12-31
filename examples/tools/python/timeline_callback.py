"""Move an ordinary SDK sphere from the frame callback."""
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
ball = tl.viz.add_sphere(radius=0.03, color="orange", name="球心")


@tl.on_frame
def update(i):
    tl.viz.set_transform(ball, position=center[i])


tl.curve("高度", height, unit="m")
tl.event("最高点", index=50)
tl.show()
