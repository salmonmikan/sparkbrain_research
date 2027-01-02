"""Experiment 8: a whole day in which no cue ever comes complete.

    python research/integration/code/wobble.py --out DIR [--first 13301] [--need 48] [--jobs 4]
    python research/integration/code/wobble.py --out DIR --beside [--need 12]
    python research/integration/code/wobble.py --out DIR --across RUN --others RUN

Hours, lines, and what is taught and read: as in whole.py. ../notes/exp8_plan_20270102.md.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import whole


class Wobble(whole.Whole):
    """As Whole, but each time one place of the cue, drawn anew, stays away."""

    def comes(self, life: Any, cue: tuple[int, ...]) -> tuple[int, ...]:
        """Drawn by the time of the life, so the same for every form."""
        away = int(np.random.default_rng([self.seed, 91, life.g.t]).integers(len(cue)))
        return tuple(p for i, p in enumerate(cue) if i != away)

    def brings(self, life: Any, which: int, away: int = -1) -> dict[str, Any]:
        """Read with whole cues as before, and with each place missing in turn (``part``)."""
        some = [super(Wobble, self).brings(life, which, i) for i in (-1, 0, 1, 2)]
        return some[0] | {"part": {k: float(np.mean([x[k] for x in some[1:]])) for k in some[0]}}

    def look(self, life: Any, which: int) -> dict[str, Any]:
        out = super().look(life, which)
        some = [self.goes(life, away=i)["runs_on"] for i in range(4)]
        out["part"] = out["part"] | {"runs_on": np.mean(some, 0).tolist()}
        return out


WAITS = replace(whole.LASTING, listens=True, wait_ms=12.0)
MAIN = {"waits": (WAITS, whole.Look())}
BESIDE = {
    "listens": (replace(WAITS, wait_ms=0.0), whole.Look(once=False)),
    "lasting": (whole.LASTING, whole.Look(once=False)),  # the form of experiment 7
    "brief": (replace(WAITS, lives_h=0), whole.Look(once=False)),  # right or not, it fades alike
    "stays": (replace(WAITS, lives_h=8000), whole.BESIDE["stays"][1]),  # for good
}

if __name__ == "__main__":
    whole.main(whole.Setup("wobble.py", __doc__, 13301, MAIN, BESIDE, Wobble))
