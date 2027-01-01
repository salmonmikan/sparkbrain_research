"""The pass lines of notes/exp8_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
ARMS = ("twice", "firm")
BLOCKS = ("a", "b")
MAIN = ("L1", "L2", "L3", "L4", "L5")  # together: yes


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in t["firm"]:
        if k in t["twice"] and (~np.isnan(t["firm"][k] - t["twice"][k])).any():
            n[f"{k}_firm-twice"] = mean(t["firm"][k] - t["twice"][k])
    return n


def lines(n: dict[str, list[float]], calm: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_the_right_rest_comes_first_more_often": n["first_firm-twice"][1] > 0
        and n["firm_first"][0] >= 0.70,
        "L2_the_changed_rule_is_learned_no_worse": n["then_firm-twice"][1] >= -0.05,
        "L3_a_changed_scene_gets_its_seat_as_often": n["unseated_firm-twice"][2] <= 0.05,
        "L4_the_scene_is_known_no_worse": n["knows_firm-twice"][1] >= -0.05,
        "L5_a_scene_away_keeps_its_seat": n["firm_away_seat"][0] >= 0.90,
        "L6_not_much_slower_right_after_the_change": n["soon_firm-twice"][1] >= -0.10,
        "L7_few_rules_in_force_are_overwritten": n["firm_bends_off"][0] <= 1.5,
        "L8_the_sparks_do_not_pile_up": n["firm_grew"][0] <= 3.0,
        "L9_also_without_exceptions": calm["first_firm-twice"][1] > 0,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp8_{b}", ARMS) for b in BLOCKS}
    calm = count(table(a.results / "exp8_none", ARMS))
    every = {arm: {k: np.concatenate([sets[b][arm][k] for b in BLOCKS]) for k in sets["a"][arm]
                   if all(k in sets[b][arm] for b in BLOCKS)}
             for arm in ARMS}  # fmt: skip
    numbers = count(every)
    final = lines(numbers, calm)
    text = json.dumps({"the_right_rest_comes_first_and_changed_rules_are_still_learned":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers, "without_exceptions": calm,
                       "blocks": {b: count(t) for b, t in sets.items()}},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
