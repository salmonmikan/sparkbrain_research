"""Was it the scene that was misheard, or did its rule change? How it was heard tells.

New next to doubt.py and weigh.py: there a scene, heard at a touch that came alone, has to lose
``gives_in`` visits in a row before its rule is taken to have changed. Here a visit counts
``clear`` times as much if the unit of that scene was the only one of its kind that fired around
the time it was heard. If a second scene fired too, it may have been that one: the visit counts
once, as before. ``clear`` = 0 goes further: a scene heard like that is not doubted at all.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scene import ALONE
from weigh import Weigh, Weighing

BEFORE, AFTER = 500, 200  # ms around the moment the scene was heard: the taps of one visit


@dataclass(frozen=True)
class Voicing(Weighing):
    clear: int = 1  # 1: not this file but doubt.py and weigh.py


class Voice(Weigh):
    way: Voicing

    def __init__(self, seed: int, way: Voicing, total_ms: int, topology: int) -> None:
        super().__init__(seed, way, total_ms, topology)
        self.lost: list[tuple[int, int]] = []  # when, which scene: heard clearly, yet it lost
        self.named = float("-inf")  # when a scene was last heard at a touch that came alone

    def stand(self, scene: int) -> None:
        if scene in self.levels:
            last = self.settled(self.marks[scene].fired)
            if 0 <= last - self.last[0] <= ALONE and self.latest < self.last[0]:
                self.named = last
        super().stand(scene)

    def only_one(self) -> bool:
        """Did one scene alone fire around the moment a scene was last heard at such a touch?"""
        at = self.named if self.way.trust else self.heard  # the latter: doubt.py has checked it
        lo, hi = at - BEFORE, at + AFTER
        return sum(any(lo <= t <= hi for t in s.fired[-40:]) for s in self.marks.values()) == 1

    def count(self, before: dict[int | None, int]) -> None:
        """A visit that has just been lost (the count of its scene went up by one)."""
        for scene, n in self.row_of.items():
            if scene is not None and n == before.get(scene, 0) + 1 and self.only_one():
                self.row_of[scene] = n - 1 + max(self.way.clear, 1)
                self.lost.append((self.g.t, scene))

    def choose(self) -> int | None:
        if self.way.clear == 0 and self.clear is not None and self.only_one():
            return self.clear
        return super().choose()

    def close(self, now: int) -> None:
        before = dict(self.row_of)
        super().close(now)
        self.count(before)

    def judge(self, early: list[int], units: np.ndarray) -> None:
        before = dict(self.row_of)
        super().judge(early, units)
        self.count(before)


__all__ = ["Voice", "Voicing"]
