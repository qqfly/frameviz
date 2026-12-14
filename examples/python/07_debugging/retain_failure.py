"""Retain a rejected measurement before drawing recovery in the live Scene."""
import argparse
from contextlib import closing
from dataclasses import dataclass
from math import cos, dist, pi, sin
from random import Random

import frameviz as fv

# Metres, station-local coordinates. Three reference targets on each fixture.
TARGETS = ((-.14, -.09, .06), (.14, -.09, .06), (0., .14, .06))
STATIONS = (("A", -.62, 0.), ("B", 0., pi/2), ("C", .62, -pi/4))
LIMIT = .010


@dataclass(frozen=True)
class Reading:
    tick: int
    mounts: tuple
    targets: tuple

    def residuals(self):
        for mount, points in zip(self.mounts, self.targets):
            for point, nominal in zip(points, TARGETS):
                yield dist(tuple(a+b for a, b in zip(mount, point)), nominal)


def sample(tick, *, healthy=False, seed=17):
    """Synthetic application input. Only the application knows how to produce it."""
    offsets = [(0., 0., 0.) for _ in STATIONS]
    points = [list(TARGETS) for _ in STATIONS]
    if not healthy:
        rng = Random(seed)
        station, axis = rng.randrange(len(STATIONS)), rng.randrange(3)
        delta = rng.choice((-1, 1)) * rng.randint(60, 130) / 1000
        if rng.randrange(2):
            offsets[station] = tuple(delta if i == axis else 0. for i in range(3))
        else:
            index = rng.randrange(len(TARGETS))
            xyz = list(points[station][index])
            xyz[axis] += delta
            points[station][index] = tuple(xyz)
    return Reading(tick, tuple(offsets), tuple(map(tuple, points)))


def draw(viz, reading):
    """Draw only the measurements needed to explain this decision."""
    viz.clear()
    for (label, x, yaw), offset, points in zip(STATIONS, reading.mounts, reading.targets):
        frame = viz.add_node(position=[x, 0, 0], quaternion=[0, 0, sin(yaw/2), cos(yaw/2)],
                             name=label, tags={"role": "station", "station": label})
        viz.add_box(size=[.44, .40, .022], position=[0, 0, -.012], parent=frame,
                    color="#64748b", name="Fixture")
        viz.add_axes(length=.10, radius=.003, parent=frame)
        viz.add_text_3d(label, [x, .29, .18], font_size=20, background_color="#334155")
        mount = viz.add_node(parent=frame, position=offset, name="Sensor",
                             tags={"role": "sensor", "station": label})
        for index, (nominal, measured) in enumerate(zip(TARGETS, points)):
            tags = {"station": label, "index": index}
            viz.add_sphere(radius=.033, position=nominal, parent=frame, color="#0ea5e9",
                           name="Reference", tags=dict(tags, role="reference"))
            viz.add_box(size=[.05]*3, position=measured, parent=mount, color="#f97316",
                        name="Reading", tags=dict(tags, role="reading"))
    result = "REJECT" if max(reading.residuals()) > LIMIT else "OK"
    viz.add_text_2d(f"Sample {reading.tick}   {result}    |    Blue spheres: reference    Orange cubes: reading",
                    x=24, y=24, font_size=17, color="#334155")
    viz.set_camera_view(eye=[.42, -2.35, 1.82], target=[0, 0, .04], up=[0, 0, 1], fov=27)


class LastFailure:
    """Single producer. Publish a complete redraw before retiring the prior scene."""

    def __init__(self, window_mode=0):
        self.window_mode = window_mode
        self.view = None

    def retain(self, reading):
        if max(reading.residuals()) <= LIMIT:
            raise ValueError("Expected a rejected sample")
        candidate = fv.open(title=f"Rejected sample {reading.tick}", window_mode=self.window_mode,
                            reuse_browser=False)
        try:
            draw(candidate, reading)
        except BaseException:
            candidate.close()
            raise
        previous, self.view = self.view, candidate
        if previous is not None:
            previous.close()

    def close(self):
        if self.view is not None:
            self.view.close()
            self.view = None


def replay(live, recorder, seed=17):
    history = []
    for tick in (41, 42, 43):
        reading = sample(tick, healthy=tick != 42, seed=seed)
        draw(live, reading)
        failed = max(reading.residuals()) > LIMIT
        if failed:
            recorder.retain(reading)  # complete the copy before recovery
        history.append(dict(sample=tick, result="reject" if failed else "ok",
                            violations=sum(d > LIMIT for d in reading.residuals())))
    return history


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-window", action="store_true")
    args = parser.parse_args()
    mode = 0 if args.no_window else 2
    with closing(fv.open(title="Live measurements", window_mode=mode)) as live, \
            closing(LastFailure(mode)) as recorder:
        print(replay(live, recorder))
        print("Recovered View", live.view_id, "| Rejected View", recorder.view.view_id, flush=True)
        try:
            live.spin()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
