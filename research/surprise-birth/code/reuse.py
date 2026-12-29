"""One stimulus, one Spark.

A Spark knows which places were touched before (its cue) and at its birth (what followed).
When the same places are touched in the same order again, it is that Spark's stimulus:

``adopt``  no other Spark is born for it. Its Spark learns how the cue comes: which of the
           places really fire, how often, and how early.
``one``    only its Spark is kept by the coming, not every Spark that happened to be right
           about most of it. A stimulus without a Spark of its own keeps the best guess only.

``Reusing`` is ``Life`` with these two switches; with both off it is ``Life``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from life import Birth, Life, Spark, UseRule

Key = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Reuse:
    adopt: bool = True
    one: bool = True
    least: float = 0.2  # a place of the cue is listened to if it fired in this share of comings
    poor: float = 0.2  # this share of comings may bring too few places to be recognised
    cull: tuple[int, ...] = ()  # control: at most this many alive in each second, drawn blindly


@dataclass
class Cue:
    """How a Spark's cue has come: for each place, how often it fired and how early."""

    key: Key
    sizes: list[int] = field(default_factory=list)  # how many of its places fired, each time
    count: dict[int, int] = field(default_factory=dict)
    lead: dict[int, float] = field(default_factory=dict)  # ms before what followed, mean

    def add(self, leads: dict[int, float]) -> None:
        self.sizes.append(len(leads))
        for u, x in leads.items():
            n = self.count[u] = self.count.get(u, 0) + 1
            self.lead[u] = self.lead.get(u, 0.0) + (x - self.lead.get(u, 0.0)) / n


class Reusing(Life):
    def __init__(self, seed: int, birth: Birth, reuse: Reuse, rule: UseRule | None,
                 total_ms: int, topology: int = 41) -> None:  # fmt: skip
        super().__init__(seed, birth, rule, total_ms, topology)
        self.reuse = reuse
        self.touched: list[tuple[int, int]] = []  # (ms, unit), whether it fired or not
        self.cues: dict[int, Cue] = {}  # slot -> what the Spark there knows of its cue
        self.key: Key = ((), ())
        self.its: Spark | None = None  # the Spark whose stimulus is coming now
        self.kept = False  # whether this touch has kept a Spark already
        self.fate = np.random.default_rng([seed, 0xC1])

    def reap(self) -> None:
        super().reap()
        if self.reuse.cull:
            most = self.reuse.cull[min(self.g.t // 1000 - 1, len(self.reuse.cull) - 1)]
            while len(self.at) > most:
                unit = int(self.fate.choice(sorted(self.at)))
                self.g.death(unit)
                self.at.pop(unit).died = self.g.t

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now, units = self.g.t, self.row[list(places)].tolist()
        self.touched = [x for x in self.touched if x[0] > now - 100]
        before = sorted({u for t, u in self.touched if 8 <= now - t <= 40})
        self.key = (tuple(before), tuple(sorted(units)))
        self.touched += [(now, u) for u in units]
        self.kept = False
        self.its = next((s for u, s in self.at.items() if self.cues[u].key == self.key), None)
        ev = super().touch(places, label)
        if self.reuse.adopt and self.its is not None:
            self.learn(self.its)
        return ev

    def leads(self) -> dict[int, float]:
        t = self.g.t
        return {u: t - 2 - a for a, u in self.felt if t - 42 <= a <= t - 10}

    def right(self, ask: Callable[[], Any]) -> tuple[Any, list[tuple[int, Any]]]:
        """What ``ask`` returns, and the Sparks it would have kept, with what each was right on."""
        right: list[tuple[int, Any]] = []
        real = self.g.hit
        self.g.hit = lambda unit, its: right.append((unit, its))  # type: ignore[method-assign]
        try:
            return ask(), right
        finally:
            self.g.hit = real  # type: ignore[method-assign]

    def keep(self, unit: int, places: Any) -> None:
        if not self.kept:
            self.g.hit(unit, places)
            self.kept = True

    def keep_one(self, right: list[tuple[int, Any]]) -> None:
        if self.its is not None:
            if any(unit == self.its.unit for unit, _ in right):
                self.keep(self.its.unit, self.its.target)
        elif right:  # the one that said most, with the least that did not come; then the oldest
            self.keep(*max(right, key=self.worth))

    def announced(self, units: np.ndarray) -> np.ndarray:
        """As in ``Life``, but only one Spark is kept by it."""
        if not self.reuse.one:
            return super().announced(units)
        said, right = self.right(lambda: super(Reusing, self).announced(units))
        if self.its is not None and self.reuse.adopt:
            self.keep(self.its.unit, self.its.target)
        self.keep_one(right)
        return np.asarray(said)

    def worth(self, x: tuple[int, Any]) -> tuple[int, int, int]:
        spark = self.at[x[0]]
        return len(x[1]), -len(spark.target), -spark.t

    def bear(self, label: str, units: np.ndarray) -> bool:
        if self.reuse.adopt and self.its is not None:
            return False
        if self.reuse.one:
            # no birth because Sparks for it are there: again only one of them is kept
            born, right = self.right(lambda: super(Reusing, self).bear(label, units))
            self.keep_one(right)
        else:
            born = super().bear(label, units)
        if born:
            cue = self.cues[self.sparks[-1].unit] = Cue(self.key)
            cue.add(self.leads())
        return born

    def learn(self, s: Spark) -> None:
        b, r, cue, leads = self.birth, self.reuse, self.cues[s.unit], self.leads()
        if len(leads) < 2:  # as at birth: nothing to learn a cue from
            return
        cue.add(leads)
        source = np.array([u for u, n in cue.count.items() if n >= r.least * len(cue.sizes)])
        lead = np.array([cue.lead[u] for u in source.tolist()])
        near = lead.min()
        # as many places as nearly every coming brought are enough
        enough = min(len(source), sorted(cue.sizes)[int(r.poor * len(cue.sizes))])
        weight = np.full(len(source), b.reach * b.threshold / enough)
        lag = float(np.clip(near - 4.0, 2.5, 22.0))
        self.g.rewire(s.unit, (source, weight, 3.0 + lead - near), lag)
        s.source, s.delay = source, np.full(len(s.target), lag)
