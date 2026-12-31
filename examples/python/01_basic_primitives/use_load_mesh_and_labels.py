"""Load a 3D pyramid and compare a model label with text pinned to the window."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from queue import Empty, Queue

import frameviz as fv


def build(viz, url):
    model = viz.load_mesh(url, color=[0.19, 0.52, 0.75], name="Loaded model")
    # A child label follows the model in 3D. The other label uses window pixels.
    viz.add_text_3d("3D label · moves with model", position=[0, 0, 1.0],
                    parent=model, color="black", background_color="rgba(255,255,255,0.9)")
    viz.add_text_2d("Screen label · stays here", x=24, y=65, color="black")
    viz.set_camera_view(eye=[2.3, -3.5, 2.2], target=[0.25, 0, 0.45])
    return model


def main():
    from serve_sample_mesh import sample_stl

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="Optional STL or DAE path or HTTP(S) URL")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        url = args.url or Path(tmp) / "pyramid.stl"
        if not args.url:
            url.write_bytes(sample_stl())
        viz = fv.open(title="Model and labels")
        try:
            viz.set_environment("minimal")
            viz.set_view_config(show_axes=False)
            events = Queue()
            for event in ("object_ready", "object_failed"):
                viz.on(event, lambda data, event=event: events.put((event, data)))
            model = build(viz, url)
            try:
                event, data = events.get(timeout=10)
            except Empty:
                parser.exit(1, "The Viewer did not finish loading the model. Check the model URL.\n")
            if event == "object_failed" or data.get("handle") != model:
                parser.exit(1, f"Model failed to load: {data.get('message', 'check the model URL')}\n")
            # Query this page even if the original load event has already passed.
            print("Model bounds before moving:", viz.get_model_status([model])[model]["world_bounds"])
            input("The blue model is ready. Press Enter to move it and its 3D label. ")
            viz.set_transform(model, position=[0.9, 0, 0])
            print("Model bounds after moving:", viz.get_model_status([model])[model]["world_bounds"])
            input("The screen label stays fixed. Press Enter to exit. ")
        finally:
            viz.close()


if __name__ == "__main__":
    main()
