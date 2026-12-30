"""The longer ago, the longer it stays.

Today a Spark's links become harder to forget by 1 every time the Spark is right, whenever
that is. Here they become harder to forget by 1 + ``much`` times the share they had faded by
since they were last right. A link needs no clock for this, only its own strength.

``flat`` is the control: the same amount more every time, faded or not.

What happens to a Spark that has only just been born (experiment 9):

``start``  its links out begin as hard to forget as if it had been right that often already
``die``    it goes only when its links have faded to this share (today 0.1). Long before that it
           is too weak to say anything, but its stimulus still finds it and brings it back
``slower`` the control: the links out of every Spark fade this many times slower, newborn or not
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np
from life import Birth, UseRule
from reuse import Reuse, Reusing


@dataclass(frozen=True)
class Stay:
    much: float = 0.0
    flat: float = 0.0
    start: float = 0.0
    die: float = 0.1
    slower: float = 1.0


TODAY = Stay()


class Spaced(Reusing):
    """``Reusing`` with ``Stay``; with nothing changed it is ``Reusing``."""

    def __init__(self, seed: int, birth: Birth, reuse: Reuse, rule: UseRule | None,
                 total_ms: int, topology: int = 41, stay: Stay = TODAY) -> None:  # fmt: skip
        if not reuse.one:
            raise ValueError("needs a coming to keep one Spark only")
        if stay.die != TODAY.die:
            birth = replace(birth, die=stay.die)
        super().__init__(seed, birth, reuse, rule, total_ms, topology)
        self.stay = stay
        self.g.slower(stay.slower)

    def keep(self, unit: int, places: Any) -> None:
        if not self.kept:
            self.g.hit_faded(unit, places, self.stay.much, self.stay.flat)
            self.kept = True

    def bear(self, label: str, units: np.ndarray) -> bool:
        born = super().bear(label, units)
        if born and self.stay.start:
            self.g.used(self.sparks[-1].unit, self.stay.start)
        return born
