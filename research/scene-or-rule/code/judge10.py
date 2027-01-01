"""The pass lines of notes/exp10_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge10.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
ARMS = ("firm", "kind")
BLOCKS = ("a", "b")
MAIN = ("L1", "L2", "L3", "L4")  # together: yes


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in t["kind"]:
        if k in t["firm"] and (~np.isnan(t["kind"][k] - t["firm"][k])).any():
            n[f"{k}_kind-firm"] = mean(t["kind"][k] - t["firm"][k])
    return n


def lines(n: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_the_sparks_of_a_scene_away_live": n["kind_away_lives"][0] >= 0.80
        and n["away_lives_kind-firm"][1] > 0,
        "L2_its_seat_still_says_its_rests": n["away_told_kind-firm"][1] > 0,
        "L3_what_was_given_up_is_forgotten_as_before": n["old_left_kind-firm"][2] <= 0.15,
        "L4_a_changed_rule_is_learned_no_worse": n["then_kind-firm"][1] >= -0.05,
        "L5_its_rests_come_back_sooner": n["regain_first_kind-firm"][1] > 0,
        "L6_the_scenes_that_stayed_are_known_no_worse": n["stay_knows_kind-firm"][1] >= -0.10,
        "L7_scenes_are_known_no_worse_on_the_whole": n["knows_after_kind-firm"][1] >= -0.05,
        "L8_the_sparks_do_not_pile_up": n["kind_alive_more"][0] <= 2.0,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp10_{b}", ARMS) for b in BLOCKS}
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
