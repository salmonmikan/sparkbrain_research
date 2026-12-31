"""Experiment 5: what follows the shared middle changes. Does a field that lets go learn it anew?

    python research/shared-middle/code/relearn.py --out DIR --topology 15100
    python research/shared-middle/code/relearn.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/relearn.py --out DIR --across ROOT # all wirings in ROOT

A -> M -> B and C -> M -> D are taught as in experiment 4, and then, four times as
long, A -> M -> D and C -> M -> B. "own" is the end of the *first* order throughout: a lead
above zero follows the first orders, below zero the changed ones.

  before  read before the change: the sets of once.py, first orders only
  keep    the same sets, change taught; a set passes on once and never lets go
  move    the same, but a set whose target failed to come 3 times in a row at the set's own cue
          loses its connections to it and passes on, once, to what came instead (let_go.py)

Reading and raw data are those of made.py. Lines: ../notes/exp5_plan_20261231.md.
"""

from __future__ import annotations

from typing import Any

import base  # noqa: F401 (first: it puts the shared code on the path)

# isort: split
import amount
import changed
import let_go
import made
import numpy as np

KINDS, LONG = ("before", "keep", "move"), 4
JUDGED = ("move", "keep_minus_move", "off_minus_move")
made.FIRST, made.NEEDED, made.SEEDS = 15100, 48, (9880, 9886)
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]
made.JUDGED, made.LEVEL = JUDGED, 1 - 0.05 / len(JUDGED)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), *rest = args
    changed.LONG[0] = 0 if kind == "before" else LONG
    let_go.LetGo.how = "move" if kind == "move" else "keep"
    return changed.life((seed, ("once", pair), *rest))


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, made.LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    for poke in made.POKES:
        out[f"keep_minus_move_{poke}"] = mean(col(f"lead_{poke}_keep") - col(f"lead_{poke}_move"))
        out[f"before_minus_keep_{poke}"] = mean(
            col(f"lead_{poke}_before") - col(f"lead_{poke}_keep")
        )
    for kind in KINDS:
        out[f"off_minus_{kind}"] = mean(col(f"lead_off_{kind}") - col(f"lead_both_{kind}"))
        out[f"below_zero_{kind}"] = int((col(f"lead_both_{kind}") < 0).sum())
    return out | {
        "verdict": {
            "learned_anew": bool(out["lead_both_move"][2] < 0),
            "by_letting_go": bool(out["keep_minus_move_both"][1] > 0),
            "by_the_sets": bool(out["off_minus_move"][1] > 0),
        }
    }


made.life, made.over_wirings = life, over_wirings

if __name__ == "__main__":
    made.main()
