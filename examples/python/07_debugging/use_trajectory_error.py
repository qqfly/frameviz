"""Compare planned and measured heights at the same sample time."""
import argparse

import frameviz as fv
import numpy as np


def samples():
    # The two series share a frame, metres and timestamps. Never pair tracks
    # by array index until the application has aligned their clocks.
    t = np.linspace(0, 1, 81)
    plan = np.column_stack((2*t - 1, 0.25*np.sin(2*np.pi*t), 0.2 + 0.25*4*t*(1-t)))
    measured = plan.copy()
    measured[:, 2] += 0.16 * (4*t*(1-t))**4
    return plan, measured


def build(viz):
    plan, measured = samples()
    dz = measured[:, 2] - plan[:, 2]
    peak = int(np.argmax(np.abs(dz)))
    viz.set_environment("minimal")
    viz.set_view_config(show_axes=False)
    viz.set_camera_view(eye=[0.65, -3.4, 1.25], target=[0, 0, 0.37])
    markers = []
    for label, track, color in [("Planned", plan, "#2563eb"), ("Measured", measured, "#ea580c")]:
        viz.add_instances("sphere", track, params={"radius": 0.016}, color=color, name=label)
        markers.append(viz.add_sphere(0.032, color=color, name=label + " sample"))
    bar = viz.add_box([0.012, 0.012, 1], color="#dc2626", name="Height error")
    slider = viz.add_widget("number", "Sample", peak, minimum=0, maximum=len(plan)-1,
                            step=1, update_mode="continuous")
    result = viz.add_widget("text", "Blue planned / orange measured", "")

    def inspect(value):
        # A typed value can be fractional even with step=1.
        i = int(value + 0.5)
        updates = [{"handle": marker, "position": track[i]}
                   for marker, track in zip(markers, (plan, measured))]
        if abs(dz[i]) > 1e-6:
            updates.append({"handle": bar, "position": (plan[i]+measured[i])/2,
                            "geometry_scale": [1, 1, abs(dz[i])]})
        viz.set_object_transforms(updates)
        viz.set_visible(bar, bool(abs(dz[i]) > 1e-6))
        viz.set_widget_value(result, f"#{i}   dz {dz[i]*1000:+.1f} mm   |   peak #{peak}")

    inspect(peak)
    viz.on_widget_change(slider, lambda event: inspect(event["value"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-window", action="store_true", help="Attach a Viewer separately")
    args = parser.parse_args()
    viz = fv.open(title="Trajectory error", width=1100, height=720,
                  window_mode=0 if args.no_window else None)
    try:
        build(viz)
    except BaseException:
        viz.close()
        raise
    print(f"View {viz.view_id} | Ctrl+C to exit", flush=True)
    viz.keep_running()
