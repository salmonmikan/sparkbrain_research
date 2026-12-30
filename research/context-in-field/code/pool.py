"""Nobody says which touch is a scene, nor makes a unit for it: experience hands out the job.

ring.py gives every new touch that comes alone an ear and a ring of its own, complete at birth.
Here the field has a few ears from the start, all alike: each listens to every door a little
(three doors together are enough), and has its nod and its ring. None stands for anything.

- The ears differ only in how late the doors reach them. The first that fires silences the rest.
- An ear that fires twice within 100 to 450 ms makes its nod fire, which turns the scene
  (ring.py's ``twice``), and
- each time an ear's nod fires, the ear's link from every door moves part of the way
  (``step``): to ``mine`` if that door fired about then, to ``other`` if it did not.

So a touch that is repeated takes the first ear that is still open to everything, and that ear
closes to the rest. That a touch came alone is asked nowhere.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass

import numpy as np
from exp2 import Lone
from ring import ECHO, LOOP, NOD, NOW, THEN, Shape, Spark

FELT = 20, 6  # ms: a door that fired this long before the nod, or after, belongs to the touch


@dataclass(frozen=True)
class Pool(Shape):
    twice: bool = True
    doors: bool = True
    keen: float = 12.0
    many: int = 8  # ears there from the start
    open: float = 0.73  # every door's link to an ear at first, times its threshold
    mine: float = 0.73
    other: float = -0.7
    step: float = 0.5  # 0: no ear ever changes
    late: float = 1.0  # ms: each ear hears the doors this much later than the one before it
    rest: float = -10.0  # ... and to itself: quiet for some 40 ms
    hush: float = -2.5  # what an ear that fires does to every other ear, times the threshold


class Pooled(Lone):
    def __init__(self, seed: int, shape: Pool, total_ms: int, topology: int) -> None:
        super().__init__(seed, shape, total_ms, topology)
        s, thr, none = shape, self.birth.threshold, np.empty(0, int)
        doors, after = list(self.doors), np.arange(1.0, LOOP, 2.0)
        self.learned: list[tuple[int, int, list[int]]] = []  # when, which ear, the doors it heard
        self.w: dict[int, np.ndarray] = {}
        self.looked: dict[int, float] = {}  # the last time its nod fired that was looked at
        for k in range(s.many):
            ear = self.new(doors, np.full(16, s.open * thr), np.full(16, 3.0 + s.late * k),
                           ([], [], []), s.keen)  # fmt: skip
            self.w[ear] = np.full(16, s.open)
            self.ears[ear] = Spark(ear, 0, none, none, none, "ear")
        for ear in self.ears:
            self.link(ear, ear, s.rest * thr, 1.0)
            for e in self.ears:
                if e != ear:
                    self.link(ear, e, s.hush * thr, 0.5)
            step = 1.0 - np.exp(-(ECHO[1] - ECHO[0]) / NOD)
            w = thr * np.array([NOW, *[THEN * step] * len(ECHO)])
            nod = self.new([ear] * len(w), w, [1.0, *ECHO], ([], [], []), NOD)
            self.looked[ear] = -1.0
            self.nods[ear] = Spark(nod, 0, np.array([ear]), none, none, "nod")
        every = [n.unit for n in self.nods.values()]
        for ear in self.ears:
            ring = self.new([*np.repeat(every, len(after)).tolist(), self.nods[ear].unit],
                            [*[s.stop] * (len(after) * len(every)), s.start],
                            [*np.tile(after, len(every)).tolist(), LOOP + 2.0], ([], [], []),
                            s.fade)  # fmt: skip
            self.rings[ring] = Spark(ring, 0, np.array([ear]), none, none, "ring")
            self.ear_of[ring] = ear
            self.link(ring, ring, s.loop, float(LOOP))

    def link(self, a: int, b: int, w: float, delay: float) -> None:
        d = ct.c_double
        if self.g.lib.sim_link(self.g.ptr, a, b, d(w), d(w), d(delay), 0) < 0:
            raise RuntimeError("no room for a link")

    def mark(self, places: tuple[int, ...]) -> None:
        """Nothing is born for a scene."""

    def run(self, ms: int) -> None:
        super().run(ms)
        for ear, nod in self.nods.items():  # once the last door of the touch has had its time
            for t in [t for t in nod.fired[-20:] if self.looked[ear] < t <= self.g.t - FELT[1]]:
                self.looked[ear] = t
                self.learn(ear, t)

    def learn(self, ear: int, t: float) -> None:
        s = self.shape
        if not s.step or not any(t - 5 <= x <= t for x in self.ears[ear].fired[-20:]):
            return  # or the nod answered echoes only
        on = np.array(
            [any(-FELT[1] <= t - x <= FELT[0] for x in d.fired[-20:]) for d in self.doors.values()]
        )
        w = self.w[ear]
        w += s.step * (np.where(on, s.mine, s.other) - w)
        late = 3.0 + s.late * list(self.ears).index(ear)
        for door, x in zip(self.doors, w.tolist(), strict=True):
            self.link(door, ear, x * self.birth.threshold, late)
        self.ears[ear].source = self.row[w > s.open / 2]
        self.learned.append((t, ear, np.nonzero(on)[0].tolist()))
