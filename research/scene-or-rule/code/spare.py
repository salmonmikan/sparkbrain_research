"""An exception that looks like another scene's touch does not count against a seat.

``Clear`` (experiment 5) let a seat take another pair about twice in a life though no rule had
changed. Looked at in four used wirings, eleven of fourteen such bends had come mostly while
*another* scene was there, one that shares a pair with the seat's scene: one touch out of rule and
the shared pair looked as if the seat's scene had come, and then the scene's own pairs counted
against that seat.

``Spare`` lets a pair go uncounted where another seat has it together with at least one more of the
last three pairs, if that seat's three pairs came whole within the last ``fresh`` seconds. (Without
``fresh`` seats that no scene has any more kept a seat from taking the pair that it had to take.)
"""

from __future__ import annotations

from dataclasses import dataclass

from clear import Clear, Clearing
from ring import LOOP


@dataclass(frozen=True)
class Sparing(Clearing):
    fresh: float = 120.0  # seconds (0: as ``Clear``)


class Spare(Clear):
    shape: Sparing

    def __init__(self, seed: int, shape: Sparing, total_ms: int, topology: int) -> None:
        self.whole: dict[int, float] = {}  # seat -> when its three pairs last came whole
        super().__init__(seed, shape, total_ms, topology)

    def three(self, *came: int) -> set[int]:
        """These pairs and, for each other cue, the last one that came."""
        cues = {self.witness[u][1] for u in came}
        return set(came) | {
            u
            for u, x in self.memos.items()
            if self.witness[u][1] not in cues and x.fired[-1:] > [self.g.t - LOOP - 4]
        }

    def weigh_all(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        came = next((u for u, w in self.witness.items() if w[1:] == (cue, rest)), None)
        three = self.three(came) if came is not None else set()
        if len(three) == 3:
            for ear in set(self.hints) - set(self.free):
                if all(self.says[u][ear] > 0 for u in three):
                    self.whole[ear] = self.g.t
        super().weigh_all(cue, rest, went)

    def count(self, unit: int, ear: int, now: int) -> None:
        if self.says[unit][ear] <= 0:
            three, since = self.three(unit, now), self.g.t - 1000.0 * self.shape.fresh
            for e in set(self.hints) - set(self.free) - {ear}:
                if self.says[unit][e] > 0 and self.whole.get(e, -1e9) > since:
                    if sum(self.says[u][e] > 0 for u in three) >= 2:
                        return
        super().count(unit, ear, now)


__all__ = ["Spare", "Sparing"]
