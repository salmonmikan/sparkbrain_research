"""The pass lines of notes/exp13_plan_20270102.md, applied to the raw rows.

python research/scene-or-rule/code/judge13.py [--results DIR] [--out OUT]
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
MAIN = ("L1", "L2", "L3", "L4")  # together: what was kept is not in the way


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in t["kin11"]:
        if k in t["firm11"] and (~np.isnan(t["kin11"][k] - t["firm11"][k])).any():
            n[f"{k}_kin11-firm11"] = mean(t["kin11"][k] - t["firm11"][k])
    for arm in ARMS:
        for when in ("swap_soon", "swap_then"):
            if when not in t[arm]:
                continue
            n[f"{arm}_{when}_new-was"] = mean(t[arm][when] - t[arm][when + "_was"])
    return n


def lines(n: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_the_new_rest_comes_no_later_in_visits_5_to_8": n["swap_then_kin11-firm11"][1] > -0.10,
        "L2_nor_in_visits_1_to_4": n["swap_soon_kin11-firm11"][1] > -0.10,
        "L3_the_old_rest_does_not_hold_on": n["swap_then_was_kin11-firm11"][2] < 0.10,
        "L4_the_new_rest_overtakes_the_old": n["kin11_swap_then_new-was"][1] > 0,
        "L5_the_two_rules_that_held_come_more": n["swap_soon_same_kin11-firm11"][1] > 0,
        "L6_a_seat_has_the_rules_of_now": n["swap_seat_kin11-firm11"][1] >= -0.10,
        "L7_the_sparks_of_a_scene_away_live": n["kin11_away_lives"][0] >= 0.80
        and n["away_lives_kin11-firm11"][1] > 0,
        "L8_the_scenes_that_stayed_are_known_no_worse": n["stay_knows_kin11-firm11"][1] >= -0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp13_{b}", ARMS) for b in BLOCKS}
    every = {arm: {k: np.concatenate([sets[b][arm][k] for b in BLOCKS]) for k in sets["a"][arm]
                   if all(k in sets[b][arm] for b in BLOCKS)}
             for arm in ARMS}  # fmt: skip
    numbers = count(every)
    final = lines(numbers)
    text = json.dumps({"what_was_kept_is_not_in_the_way_of_a_changed_rule":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers,
                       "blocks": {b: count(t) for b, t in sets.items()}},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
