"""The longer ago, the longer it stays.

Today a Spark's links become harder to forget by 1 every time the Spark is right, whenever
that is. Here they become harder to forget by 1 + ``much`` times the share they had faded by
since they were last right. A link needs no clock for this, only its own strength.

``flat`` is the control: the same amount more every time, faded or not.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from life import Birth, UseRule
from reuse import Reuse, Reusing


@dataclass(frozen=True)
class Stay:
    much: float = 0.0
    flat: float = 0.0


TODAY = Stay()


class Spaced(Reusing):
    """``Reusing`` with ``Stay``; with both at 0 it is ``Reusing``."""

    def __init__(self, seed: int, birth: Birth, reuse: Reuse, rule: UseRule | None,
                 total_ms: int, topology: int = 41, stay: Stay = TODAY) -> None:  # fmt: skip
        if not reuse.one:
            raise ValueError("needs a coming to keep one Spark only")
        super().__init__(seed, birth, reuse, rule, total_ms, topology)
        self.stay = stay

    def keep(self, unit: int, places: Any) -> None:
        if not self.kept:
            self.g.hit_faded(unit, places, self.stay.much, self.stay.flat)
            self.kept = True
