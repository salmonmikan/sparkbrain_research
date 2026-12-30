"""The pass lines of notes/exp7_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from fades import ARMS, quantities
from judge3 import Table
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
PAIRS = (("table_told", "ring_told"), ("ring_lasts", "ring_told"), ("table_told", "ring_lasts"),
         ("ring_loud", "ring_told"), ("pool_lasts", "pool"), ("ring_told", "pool"))  # fmt: skip
MAIN = ("L1", "L2", "L3", "L4")  # together: the answer
EACH = ("L2",)  # met in both blocks; the others: both blocks together


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in ARMS:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        got[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": boot(x) for arm, q in t.items() for k, x in q.items()}
    for one, other in PAIRS:
        for k in ("back_first", "mixed_first", "alive"):
            n[f"{k}_{one}-{other}"] = boot(t[one][k] - t[other][k])
    for arm, q in t.items():
        for k in ("back_first", "mixed_first"):
            n[f"{k}_{arm}_full-as_is"] = boot(q[f"{k}_full"] - q[k])
    ring, full = t["ring_told"]["back_first"], t["ring_told"]["back_first_full"]
    n["explained-left"] = boot((full - ring) - (t["table_told"]["back_first"] - full))
    got = {
        "L1_the_gap_is_there": n["back_first_table_told-ring_told"][1] > 0,
        "L2_only_the_rings_units_fade": n["ring_told_back_strength"][0] <= 0.90
        and n["table_told_back_strength"][0] >= 0.95,
        "L3_undoing_the_fading_helps": n["back_first_ring_told_full-as_is"][1] > 0,
        "L4_it_is_more_than_half": n["explained-left"][1] > 0,
        "L5_slower_fading_helps": n["back_first_ring_lasts-ring_told"][1] > 0,
        "L6_also_when_nobody_tells": n["back_first_pool_lasts-pool"][1] > 0,
        "L7_without_harm": n["mixed_first_ring_lasts-ring_told"][1] >= -0.05
        and n["pool_lasts_alive"][0] <= 18,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp7_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]]) for k in q}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["a"][k] and blocks["b"][k] if k[:2] in EACH else blocks["both"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"fading_is_why": all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
