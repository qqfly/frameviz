"""Run against a private Host with the same browser contract as stress.cpp."""
import math
import time
from frameviz.tools import Timeline


def reject(fn):
    try:
        fn()
    except (ValueError, IndexError):
        return
    raise AssertionError("invalid input accepted")


for t in ([], [1, 1], [math.nan], [math.inf]):
    reject(lambda: Timeline(t))
tl = Timeline([-1, 0, 1, 2, 3])
reject(lambda: tl.curve("bad", [0]))
reject(lambda: tl.curve("bad", [math.inf]*5))
reject(lambda: tl.curve("bad", [1]*5, labels=["x", "y"]))
reject(lambda: tl.seek(time=0, index=0))
reject(lambda: tl.seek(time=4))
reject(lambda: tl.play(rate=0))
reject(lambda: tl.event("bad", index=-1))
tl.curve("test", [[i, math.nan if i == 1 else .000060] for i in range(5)], labels=["a", "b"])
tl.points("group", [[[i, 0, 0], [0, i, 0]] for i in range(5)])
tl.event("fault", index=3)


@tl.on_frame
def frame(i):
    if i == 4:
        time.sleep(.4)
    if i == 3:
        raise ValueError("planned fault")


tl.seek(time=-.5)
assert tl.index == 0
tl.show()
tl.close()
