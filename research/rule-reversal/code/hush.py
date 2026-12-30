"""A born unit also learns what to keep quiet: the places that come though they are not the rest.

New next to scene.py: the field itself lets some cues call up places that have nothing to do with
their rest, before the rest is due. A born unit that was right looks at which places fired between
its cue and the rest without being touched: each becomes a place it quiets, by ``step`` of the way
each time. Nothing is ever let go again. A unit that is held back quiets nothing.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import numpy as np
from turn import Spark, grow
from voice import Voice, Voicing


@dataclass(frozen=True)
class Hushing(Voicing):
    hush: float = 0.0  # how much a fully learned link takes away (a place fires at about 3)
    step: float = 0.25
    soon: float = 2.5  # ms until what it takes away arrives
    whom: str = "called"
    # called: the places that came | lot: as many, but which ones is drawn once per unit |
    # all: every place but its cue and its rest, from the first time it is right


class Hush(Voice):
    way: Hushing

    def __init__(self, seed: int, way: Hushing, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)
        self.quiets: dict[int, dict[int, float]] = {}  # unit -> place's unit -> 0..1
        self.swap: dict[int, dict[int, int]] = {}  # lot: unit -> place that came -> place quieted
        self.dice = np.random.default_rng([seed, 0x9A])

    def judge(self, early: list[int], units: np.ndarray) -> None:
        if self.way.hush:
            now = self.g.t - 2  # the rest was touched 2 ms ago
            for spark in list(self.at.values()):
                if (
                    self.shares(spark.source, early)
                    and self.shares(spark.target, units)
                    and self.held.get(spark.unit, 0.0) < 0.5
                    and spark.fired
                    and spark.fired[-1] > now - 42
                ):
                    self.learn(spark, spark.fired[-1], now)
        super().judge(early, units)

    def learn(self, spark: Spark, since: float, now: int) -> None:
        mine = self.quiets.setdefault(spark.unit, {})
        others = np.setdiff1d(self.row, np.concatenate([spark.source, spark.target])).tolist()
        came = {u for t, u in self.recent if since < t < now}
        for u in others:
            if self.way.whom == "all":
                mine[u] = 1.0
            elif u in came:
                mine[u] = mine.get(u, 0.0) + self.way.step * (1.0 - mine.get(u, 0.0))
        if self.way.whom == "lot" and spark.unit not in self.swap:
            to = self.dice.permutation(others).tolist()
            self.swap[spark.unit] = dict(zip(others, to, strict=True))
        self.tell_places(self.g, spark, True)

    def tell_places(self, g: grow.Growing, spark: Spark, on: bool) -> None:
        d, swap = ct.c_double, self.swap.get(spark.unit, {})
        for u, share in self.quiets.get(spark.unit, {}).items():
            much = d(self.way.hush * share * on)
            if g.lib.sim_hush(g.ptr, spark.unit, int(swap.get(u, u)), much, d(self.way.soon)) < 0:
                raise RuntimeError("no room for another link")

    def hinder(self, spark: Spark, on: bool) -> None:
        super().hinder(spark, on)  # it sets the delay of all links of this unit
        self.tell_places(self.g, spark, not on)

    def place(self, twin: grow.Growing, scene: int | None) -> None:
        super().place(twin, scene)
        level = self.levels.get(scene, {})
        for unit in self.quiets:
            if unit in self.at:
                self.tell_places(twin, self.at[unit], level.get(unit, 0.0) < 0.5)

    def reap(self) -> None:
        super().reap()
        for unit in set(self.quiets) - set(self.at):
            self.quiets.pop(unit)
            self.swap.pop(unit, None)


def quieted(life: Any) -> list[int]:
    """How many places each living unit quiets at least half."""
    return [sum(x >= 0.5 for x in life.quiets.get(u, {}).values()) for u in life.at]


__all__ = ["Hush", "Hushing", "quieted"]
