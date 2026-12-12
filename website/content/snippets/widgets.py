import frameviz as fv

viz = fv.open()
try:
    slider = viz.add_widget("number", "X", 0, minimum=-1, maximum=1, step=0.1)
    viz.on_widget_change(slider, lambda e: print(e["value"]))
    print(len(viz.list_widgets()), viz.get_widget(slider))
    input("Drag X, then press Enter. ")
    viz.off_widget_change(slider)
    viz.remove_widget(slider)
finally:
    viz.close()
