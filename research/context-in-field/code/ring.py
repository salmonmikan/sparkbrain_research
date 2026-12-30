"""Which scene it is, held by firing instead of by a table.

The field, its born units and what makes one are those of research/surprise-birth (experiment
2's ``own``); research/rule-reversal/code/scene.py keeps the scene in a table beside the field.
Here a touch that comes alone gives birth to two units:

ear    fires when these places are touched together again;
ring   keeps itself firing through a link to itself (one spike every LOOP ms).

Every ear stops every ring and starts its own again. So the scene is whichever ring is going, and
nothing outside the field knows it. A unit that joins a cue to what follows also listens to the
rings that were going when it was born, and needs both: neither is enough alone.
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
    cue: float = 0.7  # what the cue alone, and ...
    scene: float = 0.7  # ... the ring alone bring to a joining unit, times its threshold


class Ringing(Life):
    def __init__(self, seed: int, shape: Shape, total_ms: int, topology: int) -> None:
        super().__init__(seed, shape.birth, RULE, total_ms, topology)
        self.shape = shape
        self.ears: dict[int, Spark] = {}
        self.rings: dict[int, Spark] = {}  # ring -> itself; its ear is ``ear_of``
        self.ear_of: dict[int, int] = {}
        self.last: tuple[int, tuple[int, ...], bool] = (-(10**9), (), False)

    # -- ears and rings live beside the others -----------------------------------------------

    def run(self, ms: int) -> None:
        mine = self.ears | self.rings
        self.at |= mine
        try:
            super().run(ms)
        finally:
            for unit in mine:
                del self.at[unit]

    def reap(self) -> None:
        mine = self.ears | self.rings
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
        ear = self.new(source, np.full(n, b.reach * b.threshold / n), np.full(n, 3.0),
                       (np.repeat(old, k).astype(int), np.full(k * len(old), s.stop),
                        np.tile(after, len(old))), s.keen)  # fmt: skip
        self.ears[ear] = Spark(ear, self.g.t, source, none, none, "ear")
        ears = list(self.ears)
        ring = self.new([*np.repeat(ears, k).tolist(), ear],
                        [*[s.stop] * (k * len(ears)), s.start],
                        [*np.tile(after, len(ears)).tolist(), LOOP + 2.0], ([], [], []),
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
