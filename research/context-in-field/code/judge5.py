"""The pass lines of notes/exp5_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from handed import ARMS, quantities
from judge3 import SHOWN, Table
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
PAIRS = (("pool", "pool_fixed"), ("pool", "doors"), ("pool", "ring_told"), ("pool", "table_told"),
         ("doors", "table_told"))  # fmt: skip
OWN = ("settled", "one_each", "taken")
MAIN = ("J1", "J2", "J3", "J4", "J5", "J6")  # together: the answer
POOLED = ("J7", "J8")  # lines on a difference: both blocks together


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
    n |= {f"pool_{k}": boot(t["pool"][k]) for k in OWN}
    n["pool_alive_grows"] = boot(t["pool"]["alive"] - t["pool"]["alive_240"])
    got = {
        "J1_all_kept": n["pool_sparks_kept"][0] >= 0.90
        and min(n["pool_mixed_kept"][0], n["pool_back_kept"][0]) >= 0.75,
        "J2_right_one_first_when_back": n["pool_back_first"][0] >= 0.70
        and min(n[f"pool_back{s}_first"][1] for s in (0, 1)) > 0.5,
        "J3_right_one_first_when_mixed": n["pool_mixed_first"][0] >= 0.75,
        "J4_no_more_units": n["pool_alive"][0] <= 18 and n["pool_alive_grows"][2] <= 2.0,
        "J5_hears_the_scene": n["pool_misheard"][0] <= 0.10,
        "J6_one_ear_for_each_scene": n["pool_settled"][0] >= 0.90,
        "J7_experience_does_it": n["mixed_first_pool-pool_fixed"][1] > 0,
        "J8_close_to_given_ears": n["back_first_pool-doors"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp5_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]]) for k in q}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"nobody_names_the_scene": all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
