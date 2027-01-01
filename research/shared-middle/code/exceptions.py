"""Experiment 7: now and then something else follows, though nothing has changed. Does it hold?

    python research/shared-middle/code/exceptions.py --out DIR --topology 15360
    python research/shared-middle/code/exceptions.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/exceptions.py --out DIR --across ROOT # all wirings in ROOT

The first orders are taught as in experiment 4. They go on four times as long (part 1), and then
the changed ones do (part 2). With exceptions, in both parts, each turn has the wrong one of the
two continuations with a chance of 20 %, whatever the rule has done. "own" is the end of the first
orders: a lead above zero is right after part 1, below zero after part 2.

  move   a set lets go after 3 misses in a row (experiment 5's rule), no exceptions
  movex  the same rule, with exceptions
  keepx  a set never lets go, with exceptions

One life is read after both parts, as in often.py. Lines: ../notes/exp7_plan_20270101.md.
"""

from __future__ import annotations

from typing import Any

import except_now  # what is taught, and with it often.py and made.py

# isort: split
import amount
import made
import numpy as np
import often

PARTS, HOWS = except_now.PARTS, ("move", "movex", "keepx")
KINDS = tuple(f"{how}{n}" for how in HOWS for n in PARTS)
JUDGED = ("holds", "loses_little", "by_letting_go", "follows")
LEVEL, MARGIN = 1 - 0.05 / len(JUDGED), 0.05


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    lead = {k: col(f"lead_both_{k}") for k in KINDS}
    swing = {how: lead[f"{how}1"] - lead[f"{how}2"] for how in HOWS}
    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    out |= {f"swing_{how}": mean(x) for how, x in swing.items()}
    out["swing_movex_minus_keepx"] = mean(swing["movex"] - swing["keepx"])
    out |= {f"movex{n}_minus_move{n}": mean(lead[f"movex{n}"] - lead[f"move{n}"]) for n in PARTS}
    out["movex1_minus_keepx1"] = mean(lead["movex1"] - lead["keepx1"])
    for k in KINDS:
        out[f"off_minus_{k}"] = mean(col(f"lead_off_{k}") - lead[k])
        out[f"below_zero_{k}"] = int((lead[k] < 0).sum())
    return out | {
        "verdict": {
            "holds": bool(out["lead_both_movex1"][1] > 0),
            "loses_little": bool(out["movex1_minus_move1"][1] > -MARGIN),
            "by_letting_go": bool(out["swing_movex_minus_keepx"][1] > 0),
            "follows": bool(out["lead_both_movex2"][2] < 0),
        }
    }


often.READ = {how: PARTS for how in HOWS}
made.over_wirings = over_wirings
made.FIRST, made.NEEDED, made.SEEDS = 15360, 64, (9900, 9906)
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]
made.JUDGED, made.LEVEL = JUDGED, LEVEL

if __name__ == "__main__":
    made.main()
