"""The pass lines of notes/exp4_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge4.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge3 import SHOWN, Table
from run import boot  # research/rule-reversal/code
from uneven import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]
PAIRS = (("doors", "wide"), ("doors", "wide_twice"), ("doors", "ring_told"), ("doors", "table"),
         ("doors", "table_told"), ("wide_twice", "wide"))  # fmt: skip
MAIN = ("I1", "I2", "I3", "I4", "I5")  # together: the answer
POOLED = ("I6", "I7", "I8")  # lines on a difference: both blocks together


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
        for k in ("back_first", "mixed_first", "misheard"):
            n[f"{k}_{one}-{other}"] = boot(t[one][k] - t[other][k])
    n["doors_alive_grows"] = boot(t["doors"]["alive"] - t["doors"]["alive_240"])
    got = {
        "I1_all_kept": n["doors_sparks_kept"][0] >= 0.90
        and min(n["doors_mixed_kept"][0], n["doors_back_kept"][0]) >= 0.75,
        "I2_right_one_first_when_back": n["doors_back_first"][0] >= 0.70
        and min(n[f"doors_back{s}_first"][1] for s in (0, 1)) > 0.5,
        "I3_right_one_first_when_mixed": n["doors_mixed_first"][0] >= 0.75,
        "I4_no_more_units": n["doors_alive"][0] <= 18 and n["doors_alive_grows"][2] <= 2.0,
        "I5_hears_the_scene": n["doors_misheard"][0] <= 0.10,
        "I6_the_doors_do_it": n["misheard_doors-wide"][2] < 0,
        "I7_better_when_back_than_without_doors": n["back_first_doors-wide"][1] > 0,
        "I8_close_to_being_told": n["back_first_doors-ring_told"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp4_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]]) for k in q}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"uneven_touches": all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
