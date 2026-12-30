"""Born units that make way when another one was right.

In narrow.py a wrong unit's entries lose a share of their weight, and win it back the next time
the unit is right. A unit whose stimulus comes often is right soon again, so the entries it has
in common with a rarer, like stimulus never stay weak for long.

``Contesting`` knows one more thing: whether, when a unit was wrong, another born unit had
announced what came. If so, the weight that its used entries lose goes to those entries of the
same unit that were not used: to what was missing this time. The unit as a whole loses nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from narrow import Entry
from proven import Proving


@dataclass(frozen=True)
class Contest:
    move: float = 0.25  # wrong while another was right: used entries give this share to the rest


class Contesting(Proving):
    def __init__(self, *args: Any, contest: Contest) -> None:
        super().__init__(*args)
        self.contest = contest
        self.beaten = False  # at this touch, did some born unit announce what came?
        self.moved = 0

    def settle(self, units: np.ndarray) -> None:
        now = self.g.t
        self.beaten = any(
            2 * int(np.isin(s.target, units).sum()) > len(s.target)
            for s in self.at.values()
            if any(abs(t + float(s.delay[0]) - now) <= 8 for t in s.fired[-20:])
        )
        super().settle(units)

    def lose(self, e: Entry, used: np.ndarray) -> None:
        rest = float(e.now[~used].sum())
        if not (self.beaten and used.any() and rest > 0):
            super().lose(e, used)
            return
        self.lead(e)
        self.moved += 1
        give = self.contest.move * float(e.now[used].sum())
        e.now[used] *= 1.0 - self.contest.move
        e.now[~used] *= 1.0 + give / rest
