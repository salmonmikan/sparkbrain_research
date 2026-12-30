"""Which scene it is, held by firing instead of by a table.

The field, its born units and what makes one are those of research/surprise-birth (experiment
2's ``own``); research/rule-reversal/code/scene.py keeps the scene in a table beside the field.
Here a touch that comes alone gives birth to two units:

ear    fires when these places are touched together again;
ring   keeps itself firing through a link to itself (one spike every LOOP ms).

Every ear stops every ring and starts its own again. So the scene is whichever ring is going, and
nothing outside the field knows it. A unit that joins a cue to what follows also listens to the
rings that were going when it was born, and needs both: neither is enough alone.

``twice`` (experiment 3): the ear no longer turns the switch itself. It feeds a third unit, a
nod, which needs the ear now and the ear's echo from a moment ago, and the nod turns the switch.
"""

from __future__ import annotations

import ctypes as ct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parents[1] / "rule-reversal" / "code"))  # last: ours come first

from turn import CURRENT, GAP, OWN, RULE, Birth, Life, Pair, Spark, grow  # noqa: E402

ECHO = np.arange(100.0, 450.0, 2.0)  # ms: when an ear's echo reaches its nod
NOW, THEN, NOD = 0.95, 0.65, 3.0  # ear now, its echo (times the threshold), ms a push lasts there
HUSH = np.arange(1.0, 40.0, 2.0)  # ms: an ear that has fired keeps itself quiet, if ``twice``
ALONE = 42  # ms on either side: the reach of the rule that joins two touches
LOOP = 20  # ms from one spike of a ring to its next: within the field's own delays


@dataclass(frozen=True)
class Shape:
    birth: Birth = OWN
    rings: bool = True
    loop: float = 3.0  # a ring's link to itself: ``push``, as strong as the field's own can grow
    stop: float = -2.0  # an ear's links to every ring, one every 2 ms for one round
    start: float = 6.0  # then its link to its own ring
    fade: float = 4.0  # ms a push lasts in a ring
    keen: float = 1.0  # ... and in an ear: its places must fire together to about this
    hear: float = 1.4  # all links into an ear together, times its threshold
    cue: float = 0.7  # what the cue alone, and ...
    scene: float = 0.7  # ... the ring alone bring to a joining unit, times its threshold
    twice: bool = False  # an ear is believed only when it fires again 100 to 450 ms later
    doors: bool = False  # ears listen to doors, which fire when touched and never otherwise
    shun: float = 0.0  # every place that is not the ear's own holds it back by this


def _knock(self: Any, schedule: Any) -> None:
    """A touch reaches the place and, if there are doors, its door."""
    rows = list(schedule)
    _inject(self, rows)
    if doors := getattr(self, "doors", None):
        off, unit = grow._d([r[0] for r in rows]), grow._i([doors[r[1]] for r in rows])
        self.lib.sim_inject(self.ptr, len(rows), off, unit, grow._d([10.0] * len(rows)))


_inject, grow.Growing.inject = grow.Growing.inject, _knock


class Ringing(Life):
    def __init__(self, seed: int, shape: Shape, total_ms: int, topology: int) -> None:
        super().__init__(seed, shape.birth, RULE, total_ms, topology)
        self.shape = shape
        self.ears: dict[int, Spark] = {}
        self.nods: dict[int, Spark] = {}  # ear -> the unit that believes it, if ``twice``
        self.rings: dict[int, Spark] = {}  # ring -> itself; its ear is ``ear_of``
        self.ear_of: dict[int, int] = {}
        self.last: tuple[int, tuple[int, ...], bool] = (-(10**9), (), False)
        self.doors: dict[int, Spark] = {}  # one for every place, if ``doors``
        if shape.doors:
            none = np.empty(0, int)
            for place in range(len(self.row)):
                unit = self.new([], [], [], ([], [], []), 1.0)
                self.doors[unit] = Spark(unit, 0, none, none, none, f"door {place}")
            self.g.doors = list(self.doors)  # every frozen copy knows them too

    # -- ears and rings live beside the others -----------------------------------------------

    def beside(self) -> dict[int, Spark]:
        nods = {n.unit: n for n in self.nods.values()}
        return self.ears | nods | self.rings | self.doors

    def run(self, ms: int) -> None:
        mine = self.beside()
        self.at |= mine
        try:
            super().run(ms)
        finally:
            for unit in mine:
                del self.at[unit]

    def reap(self) -> None:
        mine = self.beside()
        for unit in mine:
            del self.at[unit]
        super().reap()
        self.at |= mine

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now, (then, before, first) = self.g.t, self.last
        if self.shape.rings and first and now - then > ALONE:
            self.mark(before)
        self.last = (now, places, now - then > ALONE)
        return super().touch(places, label)

    def new(self, source: Any, w: Any, delay: Any, out: tuple[Any, Any, Any], fade: float) -> int:
        unit = self.g.birth((source, w, delay), out, threshold=self.birth.threshold, homeo=False,
                            apart=True, fade=fade)  # fmt: skip
        if unit < 0:
            raise RuntimeError("no room for another unit")
        return unit

    def mark(self, places: tuple[int, ...]) -> None:
        """This touch came alone: from now on an ear and a ring know it."""
        source, b, s = self.row[list(places)], self.birth, self.shape
        if any(set(e.source) == set(source) for e in self.ears.values()):
            return
        n, none, after = len(source), np.empty(0, int), np.arange(1.0, LOOP, 2.0)
        k = len(after)
        old = list(self.rings)
        halt = (np.repeat(old, k).astype(int), np.full(k * len(old), s.stop),
                np.tile(after, len(old)))  # fmt: skip
        doors = np.array(list(self.doors), int)
        hears, others = source, self.row[~np.isin(self.row, source)]
        if s.doors:
            hears, others = doors[list(places)], np.delete(doors, list(places))
        ear = turns = self.new(hears, np.full(n, s.hear * b.threshold / n), np.full(n, 3.0),
                               ([], [], []) if s.twice else halt, s.keen)  # fmt: skip
        self.ears[ear] = Spark(ear, self.g.t, source, none, none, "ear")
        if s.shun:
            w = ct.c_double(-s.shun * b.threshold)
            for u in others.tolist():
                self.g.lib.sim_link(self.g.ptr, u, ear, w, w, ct.c_double(3.0), 0)
        if s.twice:
            step = 1.0 - np.exp(-(ECHO[1] - ECHO[0]) / NOD)
            turns = self.new([ear] * (1 + len(ECHO)),
                             b.threshold * np.array([NOW, *[THEN * step] * len(ECHO)]),
                             [1.0, *ECHO], halt, NOD)  # fmt: skip
            self.nods[ear] = Spark(turns, self.g.t, np.array([ear]), none, none, "nod")
            d = ct.c_double
            for ms in HUSH:
                self.g.lib.sim_link(self.g.ptr, ear, ear, d(s.stop), d(s.stop), d(ms), 0)
            one = grow._d([0.0]), grow._i([ear]), grow._d([10.0])
            self.g.lib.sim_inject(self.g.ptr, 1, *one)  # the touch it is born from is its first
        every = [n.unit for n in self.nods.values()] if s.twice else list(self.ears)
        ring = self.new([*np.repeat(every, k).tolist(), turns],
                        [*[s.stop] * (k * len(every)), s.start],
                        [*np.tile(after, len(every)).tolist(), LOOP + 2.0], ([], [], []),
                        s.fade)  # fmt: skip
        self.rings[ring] = Spark(ring, self.g.t, np.array([ear]), none, none, "ring")
        self.ear_of[ring] = ear
        d = ct.c_double
        self.g.lib.sim_link(self.g.ptr, ring, ring, d(s.loop), d(s.loop), d(LOOP), 0)

    def going(self) -> list[int]:
        """The rings that fired within the last round."""
        return [r for r, s in self.rings.items() if s.fired and s.fired[-1] > self.g.t - LOOP - 2]

    def bear(self, label: str, units: np.ndarray) -> bool:
        going = self.going()
        if not going:
            return super().bear(label, units)
        b, g, s = self.birth, self.g, self.shape
        t = g.t
        early = {u: a for a, u in self.felt if t - 42 <= a <= t - 10}
        if len(early) < 2 or not len(units):
            return False
        source = np.array([*early, *going], int)
        same = [x for x in self.at.values()
                if set(x.source) & set(self.rings) == set(going) and self.shares(x.target, units)
                and self.shares(x.source[~np.isin(x.source, going)], list(early))]  # fmt: skip
        for x in same:
            g.hit(x.unit, x.target[np.isin(x.target, units)])
        if same:
            return False
        when, n, tile = np.array(list(early.values())), len(early), np.arange(1.0, LOOP + 1)
        each = s.scene * b.threshold / len(going) * (1.0 - np.exp(-1.0 / b.fade))
        lag = float(np.clip(t - 2 - (when.max() + 4.0), 2.5, 22.0))
        delay = np.full(len(units), lag)
        unit = self.new([*early, *np.repeat(going, LOOP).tolist()],
                        [*[s.cue * b.threshold / n] * n, *[each] * (LOOP * len(going))],
                        [*(3.0 + when.max() - when), *np.tile(tile, len(going))],
                        (units, np.full(len(units), b.push), delay), b.fade)  # fmt: skip
        spark = Spark(unit, t, source, units, delay, label)
        self.sparks.append(spark)
        self.at[unit] = spark
        self.last_birth = t
        return True


__all__ = ["ALONE", "CURRENT", "GAP", "LOOP", "OWN", "Life", "Pair", "Ringing", "Shape", "grow"]
