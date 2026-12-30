"""Born units that hold back only those that listen to much the same places.

In near.py a born unit that fires holds every other back, so that of several that would fire for
a cue only the first does. That was put in against mix-ups of cues that are alike. ``Kin``
chooses, when a unit is born, which of the living ones and it hold each other back.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from gather import Gather
from narrow import Narrow, Narrowed
from near import Birth, Fan, UseRule, on_or_next
from proven import Prove, Proving
from second import Second


@dataclass(frozen=True)
class Kin:
    whom: str = "alike"
    # all: every living unit, as in near.py | none
    # alike: those for which at least ``places`` of the places of one cue lie on or next to
    # places of the other, which makes both units hear them
    # lot: as many as are alike, drawn by lot
    places: int = 2


class Choosing(Narrowed):
    """Holds back whom ``Kin`` says."""

    kin = Kin()
    lots: np.random.Generator
    pairs: list[tuple[int, int]]  # at each birth: how many were held back, how many lived

    def alike(self, cue: np.ndarray, unit: int) -> bool:
        row = {u: i for i, u in enumerate(self.receptors)}
        e = self.entries[unit]
        a, b = (tuple(row[int(u)] for u in x) for x in (cue, e.source[~e.side]))
        return max(on_or_next(a, b), on_or_next(b, a)) >= self.kin.places

    def held(self, cue: np.ndarray) -> np.ndarray:
        living = super().held(cue)
        got = living
        if self.kin.whom != "all":
            got = np.array([u for u in living.tolist() if self.alike(cue, u)], int)
        if self.kin.whom == "lot":
            got = np.sort(self.lots.choice(living, len(got), replace=False))
        if self.kin.whom == "none":
            got = got[:0]
        self.pairs.append((len(got), len(living)))
        return got


class Akin(Proving):
    def __init__(self, seed: int, birth: Birth, fan: Fan, narrow: Narrow, gather: Gather,
                 second: Second, prove: Prove, kin: Kin, rule: UseRule | None, total_ms: int,
                 topology: int = 41) -> None:  # fmt: skip
        super().__init__(seed, birth, fan, narrow, gather, second, prove, rule, total_ms, topology)
        g = self.g
        g.__class__ = Choosing
        g.kin, g.pairs, g.lots = kin, [], np.random.default_rng([seed, 0xB3])

    def more(self) -> dict[str, float]:
        held, living = (float(sum(x)) for x in zip(*self.g.pairs, strict=True))
        return super().more() | {"held": held / max(living, 1.0)}
