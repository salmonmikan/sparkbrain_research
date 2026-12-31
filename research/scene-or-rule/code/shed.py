"""What nobody says any more is forgotten; what is only away is kept. Used in experiment 3.

A Spark is forgotten the more slowly the more often it was right, and that count never went down.
So the Sparks of a rule a seat gave up stayed for about as long again as the rule had held
(experiment 2: one more for every change). New (``Shed``):

row     a Spark that spoke and was wrong ``row`` times running loses its protection: from then on
        every further time it is wrong, the count of times it was right shrinks to ``shrink`` of
        what it was. Being right once ends the row. A Spark whose cue or scene does not come says
        nothing, so it is never wrong and loses nothing.
most    the control: the count goes no further than this, so that everything that does not come
        for a while is forgotten, given up or only away.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from keep import Keeping, Kept


@dataclass(frozen=True)
class Shedding(Keeping):
    row: int = 6  # 0: never
    shrink: float = 0.5
    most: float = float("inf")


class Shed(Kept):
    shape: Shedding

    def __init__(self, seed: int, shape: Shedding, total_ms: int, topology: int) -> None:
        super().__init__(seed, shape, total_ms, topology)
        self.right: dict[int, float] = {}  # Spark -> how often it was right, less what it lost
        self.wrong: dict[int, int] = {}  # Spark -> how often running it was wrong
        self.lost: list[tuple[int, int]] = []  # when a row was full, born when (of the Spark)
        # only to be read: when its seat gave up its pair, born when, right how often since
        self.old: dict[int, list[int]] = {}
        self.olds: list[list[int]] = []
        hit = self.g.hit

        def count(unit: int, targets: Any) -> None:
            hit(unit, targets)
            self.right[unit] = self.right.get(unit, 0.0) + 1
            self.wrong[unit] = 0
            if unit in self.old:
                self.old[unit][2] += 1
            if self.right[unit] > shape.most:
                self.protect(unit, shape.most)

        self.g.hit = count  # type: ignore[method-assign]

    def protect(self, unit: int, use: float) -> None:
        self.right[unit] = use
        self.g.used(unit, use)

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        t, units, slack = self.g.t, self.row[list(places)], 8 + self.shape.later
        spoke = [s for s in self.at.values() if self.shape.row
                 and any(-8 <= x + float(s.delay[0]) - t <= slack
                         for x in s.fired[-20:])]  # fmt: skip
        ev = super().touch(places, label)
        for s in spoke:
            if self.shares(s.target, units) or self.at.get(s.unit) is not s:
                continue
            self.wrong[s.unit] = n = self.wrong.get(s.unit, 0) + 1
            if n == self.shape.row:
                self.lost.append((t, s.t))
            if n >= self.shape.row:
                self.protect(s.unit, self.right.get(s.unit, 0.0) * self.shape.shrink)
        return ev

    def reap(self) -> None:
        super().reap()
        for d in self.right, self.wrong, self.old:
            for unit in set(d) - set(self.at):
                del d[unit]  # type: ignore[attr-defined]

    def put_off(self, ear: int, cue: tuple[int, ...], rest: tuple[int, ...], by: float) -> None:
        super().put_off(ear, cue, rest, by)
        for s in self.of(ear, cue, rest):
            if by:
                self.old[s.unit] = [self.g.t, s.t, 0]
                self.olds.append(self.old[s.unit])
            else:
                self.old.pop(s.unit, None)

    def of(self, ear: int, cue: tuple[int, ...], rest: tuple[int, ...]) -> list[Any]:
        """The Sparks that join this cue under this seat's ring to this rest."""
        ring = next(r for r, e in self.ear_of.items() if e == ear)
        places, units = self.row[list(cue)], self.row[list(rest)]
        return [s for s in self.at.values() if ring in s.source
                and self.shares(s.source[~np.isin(s.source, list(self.rings))], places)
                and self.shares(s.target, units)]  # fmt: skip


__all__ = ["Shed", "Shedding"]
