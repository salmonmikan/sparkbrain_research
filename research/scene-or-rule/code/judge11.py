"""The pass lines of notes/exp11_plan_20270102.md, applied to the raw rows.

python research/scene-or-rule/code/judge11.py [--results DIR] [--out OUT]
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
LATE = 10.0  # minutes
MAIN = ("L1", "L2", "L3", "L4")  # together: yes


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in t["kin11"]:
        if k in t["firm11"] and (~np.isnan(t["kin11"][k] - t["firm11"][k])).any():
            n[f"{k}_kin11-firm11"] = mean(t["kin11"][k] - t["firm11"][k])
    late = [t[arm]["seat_wait"] > LATE for arm in ARMS]
    n["late_seats"] = [float(np.mean(late[0] | late[1]))] * 3
    return n


def lines(n: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_the_sparks_of_a_scene_away_live": n["kin11_away_lives"][0] >= 0.80
        and n["away_lives_kin11-firm11"][1] > 0,
        "L2_its_seat_still_says_its_rests": n["away_told_kin11-firm11"][1] > 0,
        "L3_what_was_given_up_is_gone_after_20_min": n["old_left_20_kin11-firm11"][2] <= 0.05,
        "L4_a_changed_rule_is_learned_no_worse": n["then_kin11-firm11"][1] >= -0.05,
        "L5_and_gone_after_10_min_as_in_experiment_10": n["old_left_kin11-firm11"][2] <= 0.15,
        "L6_the_scenes_that_stayed_are_known_no_worse": n["stay_knows_kin11-firm11"][1] >= -0.10,
        "L7_scenes_are_known_no_worse_on_the_whole": n["knows_after_kin11-firm11"][1] >= -0.05,
        "L8_the_sparks_do_not_pile_up": n["kin11_alive_more"][0] <= 2.0,
        "L9_seats_come_soon": n["late_seats"][0] <= 0.02,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp11_{b}", ARMS) for b in BLOCKS}
    every = {arm: {k: np.concatenate([sets[b][arm][k] for b in BLOCKS]) for k in sets["a"][arm]
                   if all(k in sets[b][arm] for b in BLOCKS)}
             for arm in ARMS}  # fmt: skip
    numbers = count(every)
    final = lines(numbers)
    text = json.dumps({"what_is_only_away_is_kept_and_what_was_given_up_is_not":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers,
                       "blocks": {b: count(t) for b, t in sets.items()}},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
