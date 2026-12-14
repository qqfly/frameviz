"""Read one snapshot of an existing coordinate_mismatch demo, from either SDK."""
import argparse
from math import acos, degrees, dist, hypot

import frameviz as fv


def measure(state):
    # Names need not be unique. The owner tags exactly three diagnostic frames.
    frames = {}
    for obj in state["objects"]:
        tags = obj["tags"]
        if tags.get("case") == "coordinate_mismatch":
            key = tags["source"]
            if key in frames:
                raise ValueError("Duplicate diagnostic frame. Check the View ID.")
            frames[key] = obj["world_transform"]
    if set(frames) != {"world", "Left", "Right"}:
        raise ValueError("Select the View ID printed by coordinate_mismatch.")

    reference = frames["world"]
    q = reference["quaternion"]
    for side in ("Left", "Right"):
        actual = frames[side]
        mm = 1000 * dist(actual["position"], reference["position"])
        # q and -q encode the same rotation. Clamp roundoff near zero error.
        r = actual["quaternion"]
        dot = sum(a*b for a, b in zip(q, r)) / (hypot(*q) * hypot(*r))
        angle = degrees(2 * acos(min(1.0, abs(dot))))
        yield side, mm, angle


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view_id", help="View ID printed by the running example")
    args = parser.parse_args()
    viz = fv.connect(view_id=args.view_id)
    try:
        for side, mm, angle in measure(viz.get_display_state()):
            print(f"{side:5}  {mm:8.2f} mm  {angle:6.2f} deg")
    finally:
        viz.close()  # Detach only. The original program keeps running.
