"""The pass lines of notes/exp6_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge6.py [--results DIR] [--out OUT]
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


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    new, old = t["spare"], t["clear"]
    n = {f"{arm}_{k}": mean(x) for arm, q in t.items() for k, x in q.items()}
    for k in new:
        if k in old and (~np.isnan(new[k] - old[k])).any():
            n[f"{k}_spare-clear"] = mean(new[k] - old[k])
    got = {
        "L1_fewer_rules_in_force_are_overwritten": n["bends_off_spare-clear"][2] < 0
        and n["spare_bends_off"][0] <= 1.5,
        "L2_a_scene_away_keeps_its_seat": n["spare_away_seat"][0] >= 0.90,
        "L3_more_often_than_before": n["away_seat_spare-clear"][1] > 0,
        "L4_the_changed_rule_is_learned_no_worse": n["then_spare-clear"][1] >= -0.10,
        "L5_the_scene_is_known_no_worse": n["knows_spare-clear"][1] >= -0.05,
        "L6_the_right_rest_no_worse": n["first_spare-clear"][1] >= -0.05,
        "L7_known_when_it_comes_back": n["away_knows_spare-clear"][1] > 0,
        "L8_the_sparks_do_not_pile_up": n["spare_grew"][0] <= 3.0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    arms = ("clear", "spare")
    sets = {b: table(a.results / f"exp6_{b}", arms) for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()
                          if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] and (k[:2] not in EACH or blocks["a"][k] and blocks["b"][k])
             for k in blocks["both"]}  # fmt: skip
    none = lines(table(a.results / "exp6_none", arms))[1]
    final["L9_no_worse_without_exceptions"] = (
        none["knows_spare-clear"][1] >= -0.05 and none["then_spare-clear"][1] >= -0.10
    )
    text = json.dumps({"a_seat_keeps_a_rule_in_force_and_still_takes_a_changed_one":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}, "none": none},
                      indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
