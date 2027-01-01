"""The pass lines of notes/exp7_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
ARMS = ("clear", "spare", "twice")
BLOCKS = ("a", "b", "c")
MAIN = ("L1", "L2", "L3", "L4", "L5")  # together: yes


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for one, two in (("twice", "clear"), ("twice", "spare"), ("spare", "clear")):
        for k in t[one]:
            if k in t[two] and (~np.isnan(t[one][k] - t[two][k])).any():
                n[f"{k}_{one}-{two}"] = mean(t[one][k] - t[two][k])
    got = {
        "L1_fewer_rules_in_force_are_overwritten": n["bends_off_twice-clear"][2] < 0
        and n["twice_bends_off"][0] <= 1.5,
        "L2_a_changed_scene_gets_its_seat_as_often": n["unseated_twice-clear"][2] <= 0.05,
        "L3_the_changed_rule_is_learned_no_worse": n["then_twice-clear"][1] >= -0.10,
        "L4_the_scene_is_known_no_worse": n["knows_twice-clear"][1] >= -0.05,
        "L5_a_scene_away_keeps_its_seat": n["twice_away_seat"][0] >= 0.90,
        "L6_the_mend_is_what_does_it": n["unseated_twice-spare"][2] < 0,
        "L7_the_right_rest_no_worse": n["first_twice-clear"][1] >= -0.05,
        "L8_known_when_it_comes_back": n["away_knows_twice-clear"][1] > 0,
        "L9_the_sparks_do_not_pile_up": n["twice_grew"][0] <= 3.0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp7_{b}", ARMS) for b in BLOCKS}
    every = {arm: {k: np.concatenate([sets[b][arm][k] for b in BLOCKS]) for k in sets["a"][arm]
                   if all(k in sets[b][arm] for b in BLOCKS)}
             for arm in ARMS}  # fmt: skip
    final, numbers = lines(every)
    blocks = {b: lines(t) for b, t in sets.items()}
    text = json.dumps({"rules_in_force_stay_and_changed_ones_are_still_learned":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers,
                       "blocks": {b: {"lines": got, "numbers": n}
                                  for b, (got, n) in blocks.items()}},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
