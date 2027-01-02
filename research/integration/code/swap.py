"""Experiment 9: a whole day in which each cue comes with one wrong place.

    python research/integration/code/swap.py --out DIR [--first 13501] [--need 48] [--jobs 4]
    python research/integration/code/swap.py --out DIR --beside [--need 12]
    python research/integration/code/swap.py --out DIR --across RUN --others RUN

Hours, lines, and what is taught and read: as in whole.py. ../notes/exp9_plan_20270102.md.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import whole
import wobble

ALL = range(16)


class Swap(wobble.Wobble):
    """As Wobble, but another place, drawn anew too, comes instead of the one that stays away:
    for a cue one of the half that the cues of its set are from, for an order any."""

    near: Any = ALL  # where the other place may be

    def half(self, which: int) -> list[int]:
        cues, rests = ({p for x in self.sets[which] for p in x[i]} for i in (0, 1))
        return [p for p in ALL if p in cues or p not in rests]

    def swapped(self, cue: tuple[int, ...], rng: np.random.Generator, away: int) -> tuple[int, ...]:
        near = self.near if len(cue) == 3 else ALL
        other = [p for p in near if p not in cue]
        kept = [p for i, p in enumerate(cue) if i != away]
        return tuple(sorted([*kept, other[int(rng.integers(len(other)))]]))

    def comes(self, life: Any, cue: tuple[int, ...]) -> tuple[int, ...]:
        rng = np.random.default_rng([self.seed, 91, life.g.t])
        return self.swapped(cue, rng, int(rng.integers(len(cue))))

    def part(self, cue: tuple[int, ...], away: int) -> tuple[int, ...]:
        if away < 0:
            return cue
        return self.swapped(cue, np.random.default_rng([self.seed, 92, away, *cue]), away)

    def rounds(self, life: Any, which: int, *a: Any) -> None:
        self.near = self.half(which)
        super().rounds(life, which, *a)

    def brings(self, life: Any, which: int, away: int = -1) -> dict[str, Any]:
        self.near = self.half(which)
        return super().brings(life, which, away)


ALONE = replace(wobble.WAITS, alone=True, lets_off=True, shy=True)
MAIN = {"alone": (ALONE, whole.Look())}
BESIDE = {
    "waits": (wobble.WAITS, whole.Look(once=False)),  # the form of experiment 8
    "brief": (replace(ALONE, lives_h=0), whole.Look(once=False)),  # right or not, it fades alike
    "stays": (replace(ALONE, lives_h=8000), whole.BESIDE["stays"][1]),  # for good
}

if __name__ == "__main__":
    whole.main(whole.Setup("swap.py", __doc__, 13501, MAIN, BESIDE, Swap))
