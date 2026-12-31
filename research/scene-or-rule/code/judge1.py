"""The pass lines of notes/exp1_plan_20261231.md, applied to the raw rows.

python research/scene-or-rule/code/judge1.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from change import PLANS, quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
Table = dict[str, dict[str, np.ndarray]]
MAIN = ("L1", "L2", "L3", "L5", "L6")  # together: yes
EACH = ("L1", "L2", "L3")  # the mean of each block has to reach the line, too


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in PLANS["change"].arms:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        keys = dict.fromkeys(k for m in mine for k in m)
        got[arm] = {k: np.array([m.get(k, np.nan) for m in mine], float) for k in keys}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    def mean(x: np.ndarray) -> list[float]:
        return boot(x[~np.isnan(x)])

    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for one, two in (("bend_rule", "bend_same"), ("bend_rule", "stay_rule"),
                     ("bend_rule", "give_rule"), ("give_rule", "asis_rule")):  # fmt: skip
        for k in t[one]:
            if k in t[two]:
                n[f"{k}_{one}-{two}"] = mean(t[one][k] - t[two][k])
    got = {
        "L1_a_changed_rule_is_taken_as_one": n["bend_rule_right"][0] >= 0.80,
        "L2_a_new_scene_is_taken_as_one": n["bend_new_right"][0] >= 0.80,
        "L3_nothing_happens_when_nothing_changes": n["bend_same_right"][0] >= 0.80,
        "L4_even_when_they_begin_alike": n["bend_twin_right"][0] >= 0.60,
        "L5_the_new_rest_comes_first": n["odd_late_bend_rule-stay_rule"][1] > 0
        and n["bend_rule_odd_late"][1] > 1 / 3,
        "L6_the_other_scenes_stay": n["first_old_late_bend_rule-bend_same"][1] >= -0.10
        and n["old_late_bend_rule-bend_same"][1] >= -0.10,
        "L7_without_it_the_rule_is_missed": n["give_rule_right"][0] <= 0.20
        and n["asis_rule_right"][0] <= 0.20,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp1_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()
                          if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] and (k[:2] not in EACH or blocks["a"][k] and blocks["b"][k])
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"told_apart_relearned_and_the_others_stay":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
