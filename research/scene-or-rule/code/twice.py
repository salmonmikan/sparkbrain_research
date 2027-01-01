"""One exception is not enough to make a seat look alive.

``Spare`` (experiment 6) let a pair go uncounted against a seat where another seat has it, if that
other seat's three pairs had come whole within the last ``fresh`` seconds. Looked at in one used
life: a seat that no scene had any more came whole once, through one touch out of rule, and then
kept the right seat from taking the pair that it had to take.

``Twice`` asks that the other seat came whole ``times`` times within those seconds. Times closer
than ``apart`` seconds are one: within a visit the three pairs come whole again at every touch.
"""

from __future__ import annotations

from dataclasses import dataclass

from spare import Spare, Sparing


@dataclass(frozen=True)
class Doubling(Sparing):
    times: int = 2
    apart: float = 6.0  # seconds


class Twice(Spare):
    shape: Doubling

    def __init__(self, seed: int, shape: Doubling, total_ms: int, topology: int) -> None:
        self.wholes: dict[int, list[float]] = {}  # seat -> when each time ended
        super().__init__(seed, shape, total_ms, topology)

    def weigh_all(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        came = next((u for u, w in self.witness.items() if w[1:] == (cue, rest)), None)
        three = self.three(came) if came is not None else set()
        if len(three) == 3:
            for ear in set(self.hints) - set(self.free):
                if all(self.says[u][ear] > 0 for u in three):
                    ends = self.wholes.setdefault(ear, [])
                    if ends and self.g.t - ends[-1] < 1000.0 * self.shape.apart:
                        ends.pop()
                    ends.append(self.g.t)
                    del ends[: -self.shape.times]
        super().weigh_all(cue, rest, went)

    def count(self, unit: int, ear: int, now: int) -> None:
        if self.says[unit][ear] <= 0:
            three, since = self.three(unit, now), self.g.t - 1000.0 * self.shape.fresh
            for e in set(self.hints) - set(self.free) - {ear}:
                lately = sum(t > since for t in self.wholes.get(e, []))
                if self.says[unit][e] > 0 and lately >= self.shape.times:
                    if sum(self.says[u][e] > 0 for u in three) >= 2:
                        return
        super(Spare, self).count(unit, ear, now)


__all__ = ["Doubling", "Twice"]
