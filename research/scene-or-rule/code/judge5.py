"""The pass lines of notes/exp5_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
MAIN = ("L1", "L2", "L3", "L4", "L5")  # together: yes
EACH = ("L1", "L2")  # the mean of each block has to reach the line, too


def first_of(t: Table, n: int) -> Table:
    return {arm: {k: x[:n] for k, x in q.items()} for arm, q in t.items()}


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    new, old = t["clear"], t["shed"]
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in new:
        if k in old and (~np.isnan(new[k] - old[k])).any():
            n[f"{k}_clear-shed"] = mean(new[k] - old[k])
    got = {
        "L1_the_scene_is_known_more_often": n["knows_clear-shed"][1] > 0,
        "L2_in_three_of_four_visits": n["clear_knows"][0] >= 0.75,
        "L3_the_changed_rule_is_learned_no_worse": n["then_clear-shed"][1] >= -0.10,
        "L4_the_scene_away_is_kept_no_worse": n["away_seat_clear-shed"][1] >= -0.10,
        "L5_the_right_rest_no_worse": n["first_clear-shed"][1] >= -0.05,
        "L6_the_right_rest_more_often": n["first_clear-shed"][1] > 0,
        "L7_no_scene_is_taken_for_new": n["clear_many"][0] <= 4.5,
        "L8_the_sparks_do_not_pile_up": n["clear_grew"][0] <= 3.0 and n["grew_clear-shed"][2] < 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp5_{b}", ("shed", "clear")) for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()
                          if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] and (k[:2] not in EACH or blocks["a"][k] and blocks["b"][k])
             for k in blocks["both"]}  # fmt: skip
    # none and twice as many exceptions: the first wirings of block a, same scenes and changes
    dose: dict[str, dict[str, list[float]]] = {}
    for name in ("none", "fifth"):
        t = table(a.results / f"exp5_{name}", ("shed", "clear"))
        dose[name] = lines(t)[1]
        same = first_of(sets["a"], len(t["clear"]["knows"]))
        for arm, q in t.items():
            for k, x in q.items():
                if k in (was := same[arm]) and (~np.isnan(x - was[k])).any():
                    dose[name][f"{arm}_{k}_minus_tenth"] = mean(x - was[k])
    final["L9_no_worse_without_exceptions"] = dose["none"]["knows_clear-shed"][1] >= -0.05
    final["L10_better_with_twice_as_many"] = dose["fifth"]["knows_clear-shed"][1] > 0
    text = json.dumps({"the_scene_is_not_lost_and_the_changed_rule_is_learned":
                       all(final[k] for k in final if k.split("_")[0] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}, "dose": dose},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
