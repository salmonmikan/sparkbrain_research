"""Experiment 5: six hours, and new things come every hour.

    python research/integration/code/days.py --out DIR [--first 12001] [--need 48] [--jobs 4]
    python research/integration/code/days.py --out DIR --across RUN [--rerun]

Lines, and what is taught and read: as in gate.py and regate.py, at 1, 2 and 6 h.
../notes/exp5_plan_20270101.md.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import gate
import regate
import used


class Days(used.Used):
    """Of every ten minutes the first two are the same three cues as in experiments 3 and 4;
    in the next two come three others, which are new every hour and never come back."""

    def __init__(self, *a: Any, **k: Any):
        super().__init__(*a, **k)
        self.sets += [used.turn.stimuli(1_000_000 * (10 + h) + self.seed) for h in range(24)]

    def everyday(self, life: Any, blocks: int, new: bool = False) -> None:
        for _ in range(blocks):
            tag, hour = life.g.t // used.BLOCK_MS, life.g.t // used.HOUR
            self.rounds(life, 0, new, 10**6, used.BUSY_MS, tag)
            self.rounds(life, 3 + hour, False, 10**6, used.BUSY_MS, tag)
            life.run(used.BLOCK_MS - 2 * used.BUSY_MS)

    def also(self, life: Any, hour: int) -> dict[str, Any]:
        """What is left of each hour's own cues."""
        return {f"left_{hour}": [self.brings(life, 3 + h) for h in range(hour)]}


ARMS = {
    "ready": regate.READY,
    "same": regate.READY,  # its days are as in experiment 4
    # without the two switches of the runtime's PR #373
    "off": replace(regate.READY, arm=replace(regate.READY.arm, counted=0.0), grows=False),
}
SIX = gate.Setup(
    12001, ARMS, (), (("ready", "same"), ("ready", "off")), True,
    hours=(1, 2, 6), days=(("ready", Days), ("off", Days)),
)  # fmt: skip

if __name__ == "__main__":
    gate.main(SIX, __doc__, "days.py")
