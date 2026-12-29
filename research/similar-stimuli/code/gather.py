"""One born unit for all the ways a stimulus comes, on top of narrow.py.

surprise-birth's ``Reusing`` gives each stimulus one unit: no other is born for it, and only
that one is kept by its coming. There, the stimulus is the same only if exactly the same places
were touched. ``Gathering`` keeps those two switches and changes two things:

- whose stimulus it is. ``near``: the unit's that listens to most of the places touched before
  (places of its cue, or next to them) and announces most of what is touched now. ``exact``: as
  in surprise-birth.
- what the unit learns from it. ``Reusing`` lays all links into it anew, which here would take
  away its links to the places next to its cue, the links with which units hold each other back,
  and all it has narrowed. Instead, a unit that did not fire for its stimulus takes back part of
  what it has lost (``Narrow.up``, as when it is right), at the entries that came.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from narrow import Narrow, Narrowing
from near import CURRENT, Birth, Fan, Touch, UseRule
from reuse import Reuse, Reusing


@dataclass(frozen=True)
class Gather:
    whose: str = "near"  # near | exact
    regain: bool = True  # a unit that missed its stimulus opens up to how it came


class Gathering(Reusing, Narrowing):
    def __init__(self, seed: int, birth: Birth, fan: Fan, narrow: Narrow, gather: Gather,
                 rule: UseRule | None, total_ms: int, topology: int = 41) -> None:  # fmt: skip
        Narrowing.__init__(self, seed, birth, fan, narrow, rule, total_ms, topology)
        self.gather, self.reuse = gather, Reuse()
        # what ``Reusing`` keeps
        self.touched: list[tuple[float, int]] = []  # type: ignore[assignment]
        self.cues: dict[int, Any] = {}
        self.key, self.its, self.kept = ((), ()), None, False
        self.missed = 0
        self.mine: list[Any] = []  # all units whose stimulus came last, ``its`` among them

    def feel(self, x: Touch, label: str) -> None:
        if x.span or x.current != CURRENT:  # else ``touch`` does it
            now, units = self.g.t, self.row[list(x.places)].tolist()
            self.its, self.kept = None, False  # nothing before it, so nobody's
            self.touched = [y for y in self.touched if y[0] > now - 100]
            self.touched += [(now + a, u) for a, u in zip(x.at, units, strict=True)]
        super().feel(x, label)

    def announced(self, units: np.ndarray) -> np.ndarray:
        if self.gather.whose == "near":
            self.its = self.nearest(units)
        return super().announced(units)

    def nearest(self, units: np.ndarray) -> Any:
        """The unit whose stimulus this is: the one that fired for it, or else the one that
        listens hardest to what came; then the oldest."""
        now = self.g.t
        before = {u for t, u in self.touched if 8 <= now - t <= 42}
        mine: list[Any] = []
        for s in self.at.values():
            e = self.g.entries[s.unit]
            here = np.isin(e.source, list(before))
            if 2 * int(here.sum()) > len(before) and self.shares(s.target, units):
                fired = self.said(s, now)
                mine.append((fired, 0.0 if fired else float(e.now[here].sum()), -s.t, s))
        self.mine = [x[3] for x in mine]
        return max(mine, key=lambda x: x[:3])[3] if mine else None

    @staticmethod
    def said(s: Any, now: int) -> bool:
        """Did it announce what is touched now?"""
        return any(abs(t + float(s.delay[0]) - now) <= 8 for t in s.fired[-20:])

    def learn(self, s: Any) -> None:
        now = self.g.t - 2  # when it was touched
        if self.gather.regain and not self.said(s, now):
            self.missed += 1
            e = self.g.entries[s.unit]
            self.gain(e, np.isin(e.source, [u for t, u in self.felt if t < now]))
            self.g.enter(s.unit)
