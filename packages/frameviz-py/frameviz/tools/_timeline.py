import time as clock
import operator
import math
from typing import Callable, Literal, Optional, Sequence

import frameviz as fv
import numpy as np

from ._page import Page
from ._urdf import Robot
from ._skeleton import Skeleton


_PALETTE = ("#087cab", "#d55b1a", "#168465", "#8254bc", "#b13977", "#937004", "#42567b")


class Timeline:
    """Link curves and 3D poses on a strictly increasing time axis in seconds."""

    def __init__(self, t, *, layout: Literal["stacked", "side"] = "stacked") -> None:
        if layout not in ("stacked", "side"):
            raise ValueError("Expected stacked or side layout")
        self._layout = layout
        self._t = np.array(t, dtype=float, copy=True)
        if (self._t.ndim != 1 or not self._t.size or not np.isfinite(self._t).all()
                or np.any(np.diff(self._t) <= 0)):
            raise ValueError("Expected finite, strictly increasing seconds")
        self._curves, self._tracks, self._legend = [], [], []
        self._closed = self._frozen = False
        self.index: Optional[int] = None
        self._events, self._callbacks = [], []
        self._playing = self._showing = self._applying = False
        self.error = ""
        self._failure_revision = 0
        self._rate = 1.0
        self.viz = fv.open(title="Timeline", window_mode=fv.WindowMode.Manual, auto_events=False)

    def _configurable(self):
        if self._frozen or self._closed:
            raise RuntimeError("Register tracks, curves, events and callbacks before seeking or showing")

    def curve(self, name: str, y, unit: str = "", labels: Optional[Sequence[str]] = None) -> None:
        self._configurable()
        a = np.asarray(y, dtype=float)
        if a.ndim == 1:
            a = a[:, None]
        if a.ndim != 2 or not a.shape[1] or len(a) != len(self._t) or np.isinf(a).any():
            raise ValueError(f"{name}: expected N × K values without infinity")
        if labels is None:
            labels = [name] if a.shape[1] == 1 else [str(k+1) for k in range(a.shape[1])]
        if isinstance(labels, str) or len(labels) != a.shape[1]:
            raise ValueError(f"{name}: wrong number of labels")
        values = [[None if math.isnan(x) else x for x in col] for col in a.T.tolist()]
        self._curves.append(dict(name=name, unit=unit, y=values, labels=list(labels)))

    def points(self, name: str, xyz, trail: bool = True) -> None:
        self._configurable()
        a = np.array(xyz, dtype=np.float32, copy=True)
        if (a.ndim not in (2, 3) or len(a) != len(self._t) or a.shape[-1] != 3
                or not a.size or not np.isfinite(a).all()):
            raise ValueError(f"{name}: expected finite N × 3 or N × K × 3 positions")
        if a.ndim == 3:
            for j, track in enumerate(a.transpose(1, 0, 2)):
                self.points(f"{name} {j+1}", track, trail=False)
            return
        color = _PALETTE[len(self._tracks) % len(_PALETTE)]
        extent = np.ptp(a.astype(float), axis=0).max()
        radius = min(.022, max(.002, .02*extent)) if extent else .01
        if trail:
            self.viz.add_points(a, color=color, size=4, name=name + " · samples")
            if len(a) > 1:
                edges = np.column_stack((np.arange(len(a)-1), np.arange(1, len(a))))
                self.viz.add_lines(a, edges, color=color, name=name + " · path")
        self._tracks.append((self.viz.add_sphere(radius, color=color, name=name), a))
        self._legend.append(dict(name=name, color=color))

    def _check(self, index):
        if isinstance(index, (bool, np.bool_)) or not 0 <= operator.index(index) < len(self._t):
            raise IndexError("Sample out of range")
        return int(index)

    def event(self, label: str, *, index: int) -> None:
        self._configurable()
        self._events.append(dict(label=label, i=self._check(index)))

    def on_frame(self, fn: Callable[[int], None]) -> Callable[[int], None]:
        self._configurable()
        if not callable(fn):
            raise TypeError("Expected a frame callback")
        self._callbacks.append(fn)
        return fn

    def seek(self, *, index: Optional[int] = None, time: Optional[float] = None) -> None:
        if (index is None) == (time is None):
            raise ValueError("Specify exactly one of index or time")
        if time is not None:
            if not self._t[0] <= time <= self._t[-1]:
                raise ValueError("Time out of range")
            index = int(np.searchsorted(self._t, time))
            if index and time < self._t[index] and time <= self._t[index-1]/2 + self._t[index]/2:
                index -= 1
        index = self._check(index)
        self.pause()
        self._apply(index)

    def step(self, direction: int) -> None:
        if type(direction) is not int or direction not in (-1, 1):
            raise ValueError("Expected step -1 or +1")
        self.pause()
        self._apply(max(0, min(len(self._t)-1, (self.index or 0)+direction)))

    def pause(self) -> None:
        self._playing = False

    def play(self, rate: float = 1.0) -> None:
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError("Expected positive finite rate")
        now = clock.monotonic()
        self._origin = self._time_at(now) if self._playing else self._t[self.index or 0]
        self._start, self._rate = now, rate
        # Leave a pending last sample to the next tick, even at a rate change.
        self._playing = self.index != len(self._t)-1 and len(self._t) > 1 and not self.error

    def _time_at(self, now):
        return self._origin + (now-self._start)*self._rate

    def _tick(self):
        t = self._time_at(clock.monotonic())
        self._apply(int(np.searchsorted(self._t, t, side="right"))-1)
        if self.index == len(self._t)-1:
            self.pause()

    def _apply(self, index):
        self._frozen = True
        if self._applying:
            raise RuntimeError("Recursive frame update")
        if index == self.index and not self.error:
            return
        self._applying = True
        try:
            if self._tracks:
                self.viz.set_object_transforms([dict(handle=h, position=a[index]) for h, a in self._tracks])
            for fn in self._callbacks:
                fn(index)
            self.index = index
            self.error = ""
        except Exception as exc:
            self.pause()
            self._failure_revision += 1
            self.error = f"#{index} {type(exc).__name__}: {exc}"
            if not self._showing:
                raise
        finally:
            self._applying = False

    def close(self) -> None:
        self._closed = True
        if not self._showing and self.viz is not None:
            view, self.viz = self.viz, None
            view.close()

    def _dispatch(self, cmd):
        op, value = cmd["op"], cmd.get("i")
        if op == "seek":
            self.seek(index=value)
        elif op == "step":
            self.step(value)
        elif op == "play":
            self.play(value)
        elif op == "toggle":
            if self._playing:
                self.pause()
            else:
                self.play(self._rate)
        elif op == "rate":
            if self._playing:
                self.play(value)
            else:
                self._rate = value
        elif op == "pause":
            self.pause()
        elif op == "close":
            self.close()

    def show(self) -> None:
        if self._closed or self._showing:
            raise RuntimeError("Timeline is closed or already showing")
        self._showing = True
        try:
            self._apply(self.index or 0)
            if self._closed:
                return
            with Page(dict(layout=self._layout, t=self._t.tolist(), curves=self._curves, events=self._events, tracks=self._legend,
                           viewer=self.viz.get_viewer_url())) as page:
                page.launch()
                start = check = clock.monotonic()
                ready = connected = False
                ack, ack_failed, cancelled = "", False, False
                while not self._closed:
                    self.viz.poll_events()
                    now = clock.monotonic()
                    if now >= check:
                        ready = self.viz.is_viewer_ready()
                        check = now + .2
                    if page.last is None and now-start > (120 if getattr(page, "private_link", None) else 30):
                        raise RuntimeError("Browser did not connect")
                    if page.last is not None and now-page.last > 12:
                        break
                    if connected and (not ready or now-page.last > 2):
                        self.pause()
                    cmd = page.exchange(dict(
                        i=self.index, ready=ready, error=self.error,
                        failureRevision=self._failure_revision, ackCancelled=cancelled,
                        z=[] if self.index is None else [float(a[self.index, 2]) for _, a in self._tracks],
                        playing=self._playing, rate=self._rate, ack=ack, ackFailed=ack_failed))
                    if cmd is not None:
                        ack = cmd.get("id", "")
                        # A playback tick can fail after the page sent a step.
                        # Never retry that frame implicitly from an older reading.
                        cancelled = cmd["op"] == "step" and (
                            self.index is None or cmd.get("failureRevision") != self._failure_revision)
                        if not cancelled:
                            self._dispatch(cmd)
                        ack_failed = cancelled or (cmd["op"] in ("seek", "step") and bool(self.error))
                        continue
                    if ready and page.last is not None:
                        if not connected and self._playing:
                            self._origin, self._start = self._t[self.index], now
                        connected = True
                        if self._playing:
                            self._tick()
                    clock.sleep(.012)
        finally:
            self._showing = False
            self.close()

    def _drive(self, arm, frames):
        if len(frames) != len(self._t):
            raise ValueError(f"Frame #{min(len(frames), len(self._t))}: expected one row per sample")
        if arm.viz is not self.viz or arm._bound:
            raise ValueError("Expected a free tree in this View and one row per sample")
        arm._bound = True
        self.on_frame(lambda i: self.viz.set_object_transforms(arm._items(frames[i])))

    @staticmethod
    def _frames(rows, convert):
        result = []
        for i, row in enumerate(rows):
            try:
                result.append(convert(row))
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Frame #{i}: {exc}") from exc
        return result

    def joints(self, arm: Robot, q, *, names: Sequence[str]) -> None:
        self._configurable()
        self._drive(arm, self._frames(q, lambda row: arm._joint_poses(row, names)))

    def poses(self, nodes: Skeleton, X, *, space: Literal["local", "world"]) -> None:
        self._configurable()
        if isinstance(X, dict):
            for name, col in X.items():
                if len(col) != len(self._t):
                    raise ValueError(f"Frame #{min(len(col), len(self._t))}: pose count for {name}")
            X = [{k: v[i] for k, v in X.items()} for i in range(len(self._t))]
        self._drive(nodes, self._frames(X, lambda row: {
            k: v.copy() for k, v in nodes._poses(row, space).items()}))
