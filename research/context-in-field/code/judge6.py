"""The pass lines of notes/exp6_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge6.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge3 import Table
from run import boot  # research/rule-reversal/code
from seats import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]
PAIRS = (("yields", "stays"), ("yields", "spare"), ("yields", "doors"), ("yields", "ring_told"),
         ("unasked", "yields"))  # fmt: skip
MAIN = ("K1", "K2", "K3", "K4", "K5", "K6")  # together: the answer
POOLED = ("K7", "K8", "K9")  # both blocks together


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
        for k in ("new_first", "kept_first", "gone_first"):
            n[f"{k}_{one}-{other}"] = boot(t[one][k] - t[other][k])
    got = {
        "K1_new_scene_heard": n["yields_new_heard"][0] >= 0.90,
        "K2_the_others_still_heard": n["yields_kept_heard"][0] >= 0.90,
        "K3_the_idle_ear_took_it": n["yields_gave_way"][0] >= 0.80,
        "K4_new_right_one_first": n["yields_new_first"][0] >= 0.70
        and n["yields_new_first"][1] > 0.5,
        "K5_kept_right_one_first": n["yields_kept_first"][0] >= 0.75,
        "K6_no_more_units": n["yields_alive"][0] <= 18,
        "K7_yielding_does_it": n["new_first_yields-stays"][1] > 0,
        "K8_unasked_still_known": n["unasked_still_known"][0] >= 0.80,
        "K9_close_to_spare_ears": n["new_first_yields-spare"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp6_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]]) for k in q}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"an_idle_ear_gives_way": all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
