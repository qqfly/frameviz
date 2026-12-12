import frameviz as fv

viz = fv.open()
try:
    box = viz.add_box(color="orange")
    viz.set_alpha(box, 0.45)
    print(viz.get_color(box), viz.get_alpha(box), viz.get_visible(box))
    print(viz.get_transform(box, matrix=True)["matrix"])
    input("Inspect the box. Press Enter to remove it. ")
    viz.remove_objects([box])
finally:
    viz.close()
