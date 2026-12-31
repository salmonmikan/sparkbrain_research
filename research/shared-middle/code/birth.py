"""Experiment 4: a set that passes on once, to what comes right after its birth. Do the ways part?

    python research/shared-middle/code/birth.py --out DIR --topology 4900
    python research/shared-middle/code/birth.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/birth.py --out DIR --across ROOT # all wirings in ROOT

  none  nothing is added
  once  the sets of once.py: ears for the stimulus before and the present one, and, once, right
        after their birth, connections to the 32 units in the columns of the next stimulus
  same  the same, but the ears hear only the present stimulus, twice as strongly

Teaching, reading and raw data are those of made.py. Lines: ../notes/exp4_plan_20261231.md.
"""

from __future__ import annotations

from typing import Any

import base  # noqa: F401 (first: it puts the shared code on the path)

# isort: split
import amount
import made
import numpy as np
import once

KINDS = ("none", "once", "same")
JUDGED = ("once_none", "once_same", "once_off")
made.FIRST, made.NEEDED, made.SEEDS = 4900, 64, (9870, 9876)
made.KINDS, made.JOBS = KINDS, [(k, p) for k in KINDS for p in made.two.PAIRS]
made.JUDGED, made.LEVEL = JUDGED, 1 - 0.05 / len(JUDGED)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, (kind, pair), *rest = args
    if kind != "none":
        return once.life(args)
    return once._life((seed, ("none", pair), *rest))


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, made.LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    out |= {f"passes_{k}": int(col(f"passes_{k}").sum()) for k in KINDS}
    for kind in KINDS[1:]:
        for q in ("own", "other"):
            has = [
                [r[k] for p in made.two.PAIRS if (k := f"set_{q}_{kind}_{p}") in r] for r in rows
            ]
            out[f"set_{q}_{kind}"] = mean(np.array([np.mean(h) for h in has if h]))
        out[f"{kind}_minus_off"] = mean(col(f"lead_both_{kind}") - col(f"lead_off_{kind}"))
    for poke in made.POKES:
        for a, b in (("once", "none"), ("once", "same"), ("same", "none")):
            diff = col(f"lead_{poke}_{a}") - col(f"lead_{poke}_{b}")
            out[f"{a}_minus_{b}_{poke}"] = mean(diff)
    lines = ("once_minus_none_both", "once_minus_same_both", "once_minus_off")
    names = ("parts_more", "by_the_way_in", "by_the_sets")
    return out | {"verdict": {n: bool(out[k][1] > 0) for n, k in zip(names, lines, strict=True)}}


made.life, made.over_wirings = life, over_wirings

if __name__ == "__main__":
    made.main()
