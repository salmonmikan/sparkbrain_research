"""Counted after the results were seen (no pass line rests on it): experiment 7.

python research/context-in-field/code/look7.py [--results DIR]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from judge7 import table
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    a = p.parse_args()
    one, two = (table(a.results / f"exp7_{b}") for b in ("a", "b"))
    t = {arm: {k: np.concatenate([one[arm][k], two[arm][k]]) for k in q} for arm, q in one.items()}
    ring, tab = t["ring_told"], t["table_told"]
    for name, x in (
        ("left after undoing: table - ring full", tab["back_first"] - ring["back_first_full"]),
        ("ring: mixed - back", ring["mixed_first"] - ring["back_first"]),
        ("table: mixed - back", tab["mixed_first"] - tab["back_first"]),
        ("ring_lasts as it is - ring undone",
         t["ring_lasts"]["back_first"] - ring["back_first_full"]),
        ("ring stay_strength", ring["stay_strength"]),
    ):  # fmt: skip
        print(f"{name:40s}", " ".join(f"{v:+.3f}" for v in boot(x)))
    for arm in ("ring_told", "table_told"):
        x = t[arm]["back_first"]
        print(arm, "wirings with every reading right", int((x > 0.999).sum()), "of", len(x),
              "at or below .5:", int((x <= 0.5).sum()))  # fmt: skip
    gain = ring["back_first_full"] - ring["back_first"]
    print("undoing: better", int((gain > 0).sum()), "worse", int((gain < 0).sum()),
          "same", int((gain == 0).sum()))  # fmt: skip
    print("most units", {arm: float(q["alive"].max()) for arm, q in t.items()})


if __name__ == "__main__":
    main()
