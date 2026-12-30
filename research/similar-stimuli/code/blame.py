"""Born units that win weight back at the entries that have not misled them.

In narrow.py a unit that is right wins back part of what it has lost, at the entries that made it
fire. Those it has in common with a rarer, like stimulus win it back too, seven times out of
eight. ``Blaming`` remembers for each entry how often it was in on being wrong lately, and gives
less back to those. It needs to know nothing about other units.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from narrow import Entry
from proven import Proving


@dataclass(frozen=True)
class Blame:
    keep: float = 0.9  # of an entry's blame, each time the unit was right with it
    half: float = 0.5  # so much blame halves an entry's part of what is won back


class Blaming(Proving):
    def __init__(self, *args: Any, blame: Blame) -> None:
        super().__init__(*args)
        self.blame = blame
        # with the entry itself, so that no later one can come to have its id
        self.of: dict[int, tuple[Entry, np.ndarray]] = {}

    def trace(self, e: Entry) -> np.ndarray:
        return self.of.setdefault(id(e), (e, np.zeros(len(e.now))))[1]

    def lose(self, e: Entry, used: np.ndarray) -> None:
        self.trace(e)[used] += 1.0
        super().lose(e, used)

    def gain(self, e: Entry, used: np.ndarray) -> None:
        self.lead(e)
        b = self.trace(e)
        b[used] *= self.blame.keep
        part = np.where(used, e.now * 0.5 ** (b / self.blame.half), 0.0)
        lost, share = float(e.born.sum() - e.now.sum()), float(part.sum())
        if self.narrow.up and lost > 0 and share > 0:
            e.now += self.narrow.up * lost * part / share
