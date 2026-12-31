"""Use a dedicated Host for a read-only inspection exercise."""
import frameviz as fv
v = fv.open(view_config=dict(scene_tree="collapsed", show_orientation_axis=True,
                             show_widgets=True, ui_theme="light"))
v.set_environment("technical", background="#eef3f6")
v.add_box(name="Crate", size=[.6, .2, .1], pos=[.4, .3, .1])
v.set_view_config(scene_tree="expanded", ui_theme="dark")
print(v.get_view_config())
v.keep_running()
