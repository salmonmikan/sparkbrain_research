"""Experiment 6: the six hours of experiment 5, for a field whose born units quiet others only
while they answer an input.

    python research/integration/code/meek.py --out DIR [--first 13001] [--need 48] [--jobs 4]
    python research/integration/code/meek.py --out DIR --across RUN [--rerun]

Days, lines, and what is taught and read: as in days.py. ../notes/exp6_plan_20270101.md.
"""

from __future__ import annotations

from dataclasses import replace

import days
import gate
import regate

ARMS = {"meek": replace(regate.READY, meek=True), "ready": regate.READY}
MEEK = gate.Setup(
    13001, ARMS, (), (("meek", "ready"),), True,
    hours=(1, 2, 6), days=(("meek", days.Days), ("ready", days.Days)),
)  # fmt: skip

if __name__ == "__main__":
    gate.main(MEEK, __doc__, "meek.py")
