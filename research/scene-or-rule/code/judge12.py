"""The pass lines of notes/exp12_plan_20270102.md, applied to the raw rows.

python research/scene-or-rule/code/judge12.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm11", "kin11")
BLOCKS = ("a", "b", "c", "d")
MAIN = ("L1", "L2", "L3")  # together: yes
WITHIN = (("", "_cut"), ("_other", "_cut"), ("", "_other"))  # the same moments, read twice


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in t["kin11"]:
        if k in t["firm11"] and (~np.isnan(t["kin11"][k] - t["firm11"][k])).any():
            n[f"{k}_kin11-firm11"] = mean(t["kin11"][k] - t["firm11"][k])
    for arm in ARMS:
        for when in ("return", "return1"):
            for one, two in WITHIN:
                name = f"{arm}_{when}{one or '_whole'}-{two[1:]}"
                n[name] = mean(t[arm][when + one] - t[arm][when + two])
    return n


def lines(n: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_its_rests_come_first_sooner_on_its_first_visit": n["return1_kin11-firm11"][1] > 0,
        "L2_without_what_was_kept_they_do_not": n["kin11_return1_whole-cut"][1] > 0,
        "L3_without_as_much_of_another_scene_they_do": n["kin11_return1_other-cut"][1] > 0,
        "L4_over_both_first_visits_too": n["return_kin11-firm11"][1] > 0,
        "L5_the_sparks_of_a_scene_away_live": n["kin11_away_lives"][0] >= 0.80
        and n["away_lives_kin11-firm11"][1] > 0,
        "L6_what_was_given_up_is_gone_after_20_min": n["old_left_20_kin11-firm11"][2] <= 0.05,
        "L7_a_changed_rule_is_learned_no_worse": n["then_kin11-firm11"][1] >= -0.05,
        "L8_the_scenes_that_stayed_are_known_no_worse": n["stay_knows_kin11-firm11"][1] >= -0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp12_{b}", ARMS) for b in BLOCKS}
    every = {arm: {k: np.concatenate([sets[b][arm][k] for b in BLOCKS]) for k in sets["a"][arm]
                   if all(k in sets[b][arm] for b in BLOCKS)}
             for arm in ARMS}  # fmt: skip
    numbers = count(every)
    final = lines(numbers)
    text = json.dumps({"what_was_kept_helps_when_the_scene_comes_back":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers,
                       "blocks": {b: count(t) for b, t in sets.items()}},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
