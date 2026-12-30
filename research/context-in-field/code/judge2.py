"""The pass lines of notes/exp2_plan_20261230.md, applied to the raw rows.

python research/context-in-field/code/judge2.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from exp2 import ARMS, quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
Table = dict[str, dict[str, np.ndarray]]
SHOWN = ("mixed_first", "back0_first", "back1_first", "back_first", "back_turned", "mixed_turned",
         "mixed_kept", "back_kept", "sparks_kept", "back_right", "misheard", "late_right",
         "stood", "alive_240", "alive")  # fmt: skip
PAIRS = (("ring", "table"), ("ring_told", "ring"), ("table_told", "table"),
         ("ring_told", "table_told"))  # fmt: skip
MAIN = ("G1", "G2", "G3", "G4")  # together: the answer
POOLED = ("G5", "G6", "G7")  # lines on a difference: both blocks together


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in ARMS:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        got[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": boot(q[k]) for arm, q in t.items() for k in SHOWN}
    for one, other in PAIRS:
        for k in ("back_first", "mixed_first"):
            n[f"{k}_{one}-{other}"] = boot(t[one][k] - t[other][k])
    n["ring_alive_grows"] = boot(t["ring"]["alive"] - t["ring"]["alive_240"])
    got = {
        "G1_all_kept": n["ring_sparks_kept"][0] >= 0.90
        and min(n["ring_mixed_kept"][0], n["ring_back_kept"][0]) >= 0.75,
        "G2_right_one_first_when_back": n["ring_back_first"][0] >= 0.70
        and min(n[f"ring_back{s}_first"][1] for s in (0, 1)) > 0.5,
        "G3_right_one_first_when_mixed": n["ring_mixed_first"][0] >= 0.75,
        "G4_no_more_units": n["ring_alive"][0] <= 18 and n["ring_alive_grows"][2] <= 2.0,
        "G5_not_far_below_the_table": n["back_first_ring-table"][1] >= -0.15,
        "G6_mishearing_costs": n["back_first_ring_told-ring"][1] > 0,
        "G7_told_as_good_as_the_table_told": n["back_first_ring_told-table_told"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp2_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]]) for k in q}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"four_scenes_and_back": all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
