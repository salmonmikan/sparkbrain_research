"""use-dependent-forgetting, experiment 5: a rule that keeps both the difference and the firing.

    python research/use-dependent-forgetting/code/refill.py --out research/use-dependent-forgetting/results/exp5 --topologies 71 72 73 74 75 76 77 78 --first-seed 1200

Experiment 4 found that the input-use rule keeps the often/rare difference on other wirings but
loses about a third of the field's own firing. Here the same measurements, on wirings not used
before, for a rule that also refills: a unit that fires too little gets its remaining inputs
multiplied up toward its starting total (rule.py, step 4). One more arm tests the cause: the
connections neither place uses stop fading. Plan and lines: ../notes/exp5_plan_20261228.md.
About half an hour on four cores. ``--check`` recalculates every number from the raw files.
"""  # noqa: E501

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from wirings import CHECKS, NEW, TRACE_AT, Plan, main  # noqa: E402

BASE = {"idle": 0.01, "idle_use": 0.0, "tau_ms": 20_000.0}  # new_i01_t20 of experiment 3 and 4
REFILL = {"tau_ms": 10_000.0, "refill_ms": 1000.0, "refill_hz": 4.0}
R, R_OLD, KEPT = "refill", "refill_count_all", "unused_kept"
ARMS: dict[str, dict[str, float] | None] = {
    "off": None,
    NEW: BASE,
    R: {**BASE, **REFILL},
    R_OLD: {**{k: v for k, v in BASE.items() if k != "idle_use"}, **REFILL},
    KEPT: BASE,
}
EARLY = (60_000, TRACE_AT)
PLAN = Plan(
    "refill.py",
    ARMS,
    {
        "freq": (("left", "right"), 20, ("off", NEW, R, R_OLD, KEPT), CHECKS),
        "n1": (("forward", "backward"), 1, ("off", NEW, R), EARLY),
        "n20": (("forward", "backward"), 20, ("off", NEW, R), EARLY),
    },
    pairs=((R, NEW), (R, R_OLD), (KEPT, NEW)),
    unfading=(KEPT,),
)

if __name__ == "__main__":
    raise SystemExit(main(plan=PLAN, about=__doc__))
