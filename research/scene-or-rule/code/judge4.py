"""The pass lines of notes/exp4_plan_20261231.md, applied to the raw rows.

python research/scene-or-rule/code/judge4.py [--results DIR] [--out OUT]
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
MAIN = ("L1", "L2", "L3", "L4")  # together: yes
EACH = ("L1", "L4")  # the mean of each block has to reach the line, too
PAIRS = (("shed", "keep"), ("steady", "shed"), ("steady", "keep"))


def table(folder: Path, arms: tuple[str, ...]) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in arms:  # given: how often a seat was given up
        mine = [quantities(r) | {"given": len(r["gone"])} for r in rows if r["arm"] == arm]
        keys = dict.fromkeys(k for m in mine for k in m)
        got[arm] = {k: np.array([m.get(k, np.nan) for m in mine], float) for k in keys}
    return got


def mean(x: np.ndarray) -> list[float]:
    return boot(x[~np.isnan(x)])


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for one, two in PAIRS:
        for k in t[one]:
            if k in t[two] and (~np.isnan(t[one][k] - t[two][k])).any():
                n[f"{k}_{one}-{two}"] = mean(t[one][k] - t[two][k])
    got = {
        "L1_the_right_rest_no_worse": n["first_shed-keep"][1] >= -0.05,
        "L2_the_scene_away_no_worse": n["away_lives_shed-keep"][1] >= -0.10,
        "L3_nor_what_it_answers": n["away_told_shed-keep"][1] >= -0.10,
        "L4_still_fewer_sparks": n["grew_shed-keep"][0] <= -4.0 and n["grew_shed-keep"][2] < 0,
        "L6_two_cues_give_up_fewer_seats": n["given_steady-shed"][2] < 0,
        "L7_and_stand_right_more_often": n["stands_steady-shed"][1] > 0,
        "L8_the_sparks_do_not_pile_up": n["shed_grew"][0] <= 2.0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    arms = PLANS["tenth"].arms
    sets = {b: table(a.results / f"exp4_{b}", arms) for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()
                          if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] and (k[:2] not in EACH or blocks["a"][k] and blocks["b"][k])
             for k in blocks["both"]}  # fmt: skip
    # how much the exceptions themselves cost: the same wirings and scenes, block a
    tenth, dose = sets["a"]["shed"], {}
    for name in ("none", "fifth"):
        other = table(a.results / f"exp4_{name}", ("shed",))["shed"]
        dose[name] = {k: mean(x) for k, x in other.items()}
        dose[f"{name}-tenth"] = {k: mean(x - tenth[k]) for k, x in other.items()
                                 if k in tenth and (~np.isnan(x - tenth[k])).any()}  # fmt: skip
    final["L5_the_exceptions_cost_the_scene"] = dose["none-tenth"]["stands"][1] > 0.10
    text = json.dumps({"forgetting_does_no_harm_where_rests_are_now_and_then_wrong":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": dict(sorted(final.items())), "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}, "dose": dose},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
