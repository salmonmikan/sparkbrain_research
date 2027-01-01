"""The pass lines of notes/exp9_plan_20270101.md, applied to the raw rows.

python research/scene-or-rule/code/judge9.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from judge1 import Table
from judge4 import mean, table

HERE = Path(__file__).resolve().parents[1]
CASES = ("short", "long", "unmet")  # away for 14 minutes, for 3 hours, never met
PAIRS = (("long", "unmet"), ("long", "short"), ("short", "unmet"))
MAIN = ("L1", "L2", "L3")  # together: yes


def count(t: Table) -> dict[str, list[float]]:
    n = {f"{case}_{k}": mean(x) for case, q in t.items() for k, x in q.items()}
    for one, two in PAIRS:
        for k in t[one]:
            if k in t[two] and (~np.isnan(t[one][k] - t[two][k])).any():
                n[f"{k}_{one}-{two}"] = mean(t[one][k] - t[two][k])
    return n


def lines(n: dict[str, list[float]]) -> dict[str, bool]:
    return {
        "L1_the_seat_is_still_there": n["long_away_seat"][0] >= 0.90,
        "L2_the_scene_is_known_sooner_than_a_new_one": n["regain_knows_long-unmet"][1] > 0,
        "L3_its_rests_come_back_sooner_than_new_ones": n["regain_first_long-unmet"][1] > 0,
        "L4_known_as_well_as_after_14_minutes": n["regain_knows_long-short"][1] >= -0.10,
        "L5_what_the_seat_says_has_faded": n["away_told_long-short"][2] < 0,
        "L6_the_scenes_that_stayed_are_known_no_worse": n["stay_knows_long-short"][1] >= -0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    numbers = count({c: table(a.results / f"exp9_{c}", ("firm",))["firm"] for c in CASES})
    final = lines(numbers)
    text = json.dumps({"a_scene_away_for_hours_is_regained_sooner_than_a_new_one":
                       all(final[k] for k in final if k[:2] in MAIN),
                       "final": final, "numbers": numbers}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
