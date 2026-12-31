"""The pass lines of notes/exp3_plan_20261231.md, applied to the raw rows.

python research/scene-or-rule/code/judge3.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from outgrow import PLANS, quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
MAIN = ("L1", "L2", "L3", "L4", "L5")  # together: yes
EACH = ("L1", "L2", "L3")  # the mean of each block has to reach the line, too
PAIRS = (("shed", "keep"), ("shed", "most"), ("most", "keep"))


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in PLANS["away"].arms:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        keys = dict.fromkeys(k for m in mine for k in m)
        got[arm] = {k: np.array([m.get(k, np.nan) for m in mine], float) for k in keys}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    def mean(x: np.ndarray) -> list[float]:
        return boot(x[~np.isnan(x)])

    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for one, two in PAIRS:
        for k in t[one]:
            if k in t[two] and (~np.isnan(t[one][k] - t[two][k])).any():
                n[f"{k}_{one}-{two}"] = mean(t[one][k] - t[two][k])
    got = {
        "L1_the_sparks_do_not_pile_up": n["shed_grew"][0] <= 2.0,
        "L2_the_given_up_go": n["shed_old_left"][0] <= 0.30,
        "L3_the_scene_away_is_kept": n["shed_away_lives"][0] >= 0.90,
        "L4_and_no_less_than_without": n["away_told_shed-keep"][1] >= -0.10,
        "L5_the_right_rest_no_worse": n["first_shed-keep"][1] >= -0.05,
        "L6_without_they_pile_up": n["keep_grew"][0] >= 4.0 and n["grew_shed-keep"][2] < 0,
        "L7_forgetting_all_alike_loses_the_scene": n["away_lives_shed-most"][1] > 0
        and n["away_told_shed-most"][1] > 0,
        "L8_the_seats_as_before": n["shed_many"][0] <= 4.5 and n["shed_stands"][0] >= 0.90,
        "L9_nor_much_worse_after_the_return": n["after_first_shed-keep"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp3_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()
                          if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] and (k[:2] not in EACH or blocks["a"][k] and blocks["b"][k])
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"forgets_the_given_up_and_keeps_the_scene_that_is_away":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
