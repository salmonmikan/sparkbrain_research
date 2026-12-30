"""Born units that lose less when they are wrong, the more often they have been right.

In narrow.py a wrong unit's entries lose the same share whatever it did before. ``Proving``
makes that share smaller for a unit with a record of being right.

Two ways to let go when what follows a stimulus has changed for good (experiment 9):

- ``spare = "alike"``: a unit is spared only if something merely like its own cue made it fire.
  If its whole own cue had come and something else followed, it takes the loss in full.
- ``most``: a record counts for no more than so many times right in a row, so that as many
  times wrong undo it, however old it is.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from gather import Gather
from narrow import Entry, Narrow
from near import Birth, Fan, UseRule
from second import Second, Seconding


@dataclass(frozen=True)
class Prove:
    by: str = "ahead"
    # times: how often it was right | ahead: how much more often right than wrong
    # rate: the share of its verdicts that were right
    half: float = 10.0  # times, ahead: so many halve the loss
    whose: str = "own"  # own | lot: the record of a living unit drawn by lot
    spare: str = "any"  # any: whatever made it fire | alike: not if its whole own cue did
    most: float = 0.0  # ahead: the lead never grows beyond this; 0 = it may


class Proving(Seconding):
    def __init__(self, seed: int, birth: Birth, fan: Fan, narrow: Narrow, gather: Gather,
                 second: Second, prove: Prove, rule: UseRule | None, total_ms: int,
                 topology: int = 41) -> None:  # fmt: skip
        super().__init__(seed, birth, fan, narrow, gather, second, rule, total_ms, topology)
        self.prove, self.full = prove, narrow
        self.taken: list[float] = []  # of the loss in full, at each loss
        self.whole = 0  # losses taken in full because the whole own cue had come

    def share(self, e: Entry) -> float:
        """How much of the loss in full does a unit with this record take?"""
        c = self.prove
        if c.by == "rate":
            return (e.wrong + 1) / (e.right + e.wrong + 2)
        n = e.right if c.by == "times" else max(0, e.right - e.wrong)
        if c.most:
            n = self.lead(e)
        return 1.0 / (1.0 + n / c.half)

    def lead(self, e: Entry) -> float:
        """How far right is ahead of wrong, never beyond ``most`` on the way here."""
        right, wrong = e.right - e.seen[0], e.wrong - e.seen[1]  # one verdict at most is new
        e.lead = min(self.prove.most, max(0.0, e.lead + right - wrong))
        e.seen = (e.right, e.wrong)
        return e.lead

    def gain(self, e: Entry, used: np.ndarray) -> None:
        self.lead(e)
        super().gain(e, used)

    def lose(self, e: Entry, used: np.ndarray) -> None:
        judge = e
        if self.prove.whose == "lot":
            judge = self.g.entries[int(self.lot.choice(sorted(self.at)))]
        self.lead(e)
        x = self.share(judge)
        if self.prove.spare == "alike" and used[~e.side].all():
            x, self.whole = 1.0, self.whole + 1
        self.taken.append(x)
        self.narrow = replace(self.full, down=self.full.down * x)
        super().lose(e, used)
        self.narrow = self.full

    def more(self) -> dict[str, float]:
        return {"taken": float(np.mean(self.taken)) if self.taken else 1.0}
