"""A second born unit for a stimulus, when none of its own fired for it, on top of gather.py.

``Gathering`` never lets another unit be born for a stimulus that has one. But one unit cannot
take every way its stimulus comes. ``Seconding`` counts how often in a row the stimulus came and
no unit of it fired. After ``after`` such misses the next unit may be born, wired as always to
what has just come. A stimulus has at most ``most`` units.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from gather import Gather, Gathering
from narrow import Narrow
from near import Birth, Fan, UseRule


@dataclass(frozen=True)
class Second:
    after: int = 1  # misses in a row, this one included, before another may be born
    most: int = 2  # units per stimulus; 0 = any number


class Seconding(Gathering):
    def __init__(self, seed: int, birth: Birth, fan: Fan, narrow: Narrow, gather: Gather,
                 second: Second, rule: UseRule | None, total_ms: int, topology: int = 41,
                 ) -> None:  # fmt: skip
        super().__init__(seed, birth, fan, narrow, gather, rule, total_ms, topology)
        self.second = second
        self.in_a_row: dict[int, int] = {}  # slot -> misses since a unit of its stimulus fired
        self.seconds = 0  # units born for a stimulus that had one

    def announced(self, units: np.ndarray) -> np.ndarray:
        said = super().announced(units)  # finds ``its`` and ``mine``
        if self.its is not None:
            hit = self.said(self.its, self.g.t)
            for s in self.mine:
                self.in_a_row[s.unit] = 0 if hit else self.in_a_row[s.unit] + 1
        return said

    def wanting(self) -> bool:
        """Did the units of this stimulus miss it often enough for another?"""
        c = self.second
        if self.its is None or (c.most and len(self.mine) >= c.most):
            return False
        return max(self.in_a_row[s.unit] for s in self.mine) >= c.after

    def bear(self, label: str, units: np.ndarray) -> bool:
        if not self.wanting():
            born = super().bear(label, units)
        else:  # as if it were nobody's, and though the new one may listen to the same places
            its, birth = self.its, self.birth
            self.its, self.birth = None, replace(birth, twin=True)
            try:
                born = super().bear(label, units)
            finally:
                self.its, self.birth = its, birth
            if born:
                self.seconds += 1
                self.in_a_row |= {s.unit: 0 for s in self.mine}
        if born:
            self.in_a_row[self.sparks[-1].unit] = 0
        return born

    def learn(self, s: Any) -> None:
        if self.sparks[-1].t != self.g.t:  # else the new one takes this way of coming
            super().learn(s)
