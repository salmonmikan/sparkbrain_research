"""The pass lines of notes/exp5_plan_20261229.md, applied to the raw rows.

python research/rule-reversal/code/judge5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
import numpy as np
from exp5 import quantities
from judge2 import HERE, Table, table
from judge4 import joined
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
PARTS = ("alike", "four", "two")
POOLED = ("E3", "E5", "E6", "E7", "E8", "E9")  # judged on both sets of wirings together
MAIN = ("E1", "E2", "E3", "E4")
SHOWN = ("mixed_first", "mixed_turned", "mixed_kept", "back_first", "back0_first", "back1_first",
         "back_turned", "back_couple", "back_kept", "back_does", "sparks_kept", "misheard",
         "late_right")  # fmt: skip
PAIRS = (("doubt", "plain"), ("told", "plain"), ("told", "doubt"), ("doubt", "guess"),
         ("guess", "plain"))  # fmt: skip


def picked(q: dict[str, np.ndarray]) -> list[float]:
    """Only wirings in which another scene was put up at all."""
    return boot(q["picked"][q["doubted"] > 0])


def late(t: Table) -> tuple[list[float], int]:
    """How much sooner the right scene stands again, in wirings that mishear in either arm."""
    me, plain = t["doubt"], t["plain"]
    often = np.minimum(me["misheard"], plain["misheard"]) > 0
    d = (me["late_right"] - plain["late_right"])[often]
    return (boot(d) if often.any() else [0.0] * 3), int(often.sum())


def lines(alike: Table, four: Table, two: Table) -> tuple[dict[str, bool], dict[str, object]]:
    n: dict[str, list[float]] = {}
    count: dict[str, int] = {}
    for part, t in zip(PARTS, (alike, four, two), strict=True):
        for arm, q in t.items():
            n.update({f"{part}_{arm}_{k}": boot(q[k]) for k in SHOWN})
            if arm in ("doubt", "guess"):
                n[f"{part}_{arm}_picked"] = picked(q)
        for one, other in PAIRS:
            if one in t and other in t:
                for k in ("back_first", "back_turned", "mixed_first"):
                    n[f"{part}_{k}_{one}-{other}"] = boot(t[one][k] - t[other][k])
        n[f"{part}_late_right_doubt-plain"], count[f"{part}_misheard_in"] = late(t)
        count[f"{part}_wirings"] = len(t["plain"]["misheard"])
    both = ("alike", "four")
    got = {
        "E1_all_kept": min(n[f"{p}_doubt_sparks_kept"][0] for p in both) >= 0.90
        and min(n[f"alike_doubt_{k}_kept"][0] for k in ("mixed", "back")) >= 0.75,
        "E2_right_one_first_when_back": n["alike_doubt_back_first"][0] >= 0.70
        and min(n[f"alike_doubt_back{s}_first"][1] for s in (0, 1)) > 0.5,
        "E3_better_than_without": n["alike_back_first_doubt-plain"][1] > 0,
        "E4_picks_the_right_scene": min(n[f"{p}_doubt_picked"][0] for p in both) >= 0.80,
        "E5_better_than_by_lot": n["alike_back_first_doubt-guess"][1] > 0,
        "E6_stands_right_sooner": min(n[f"{p}_late_right_doubt-plain"][1] for p in both) > 0,
        "E7_also_with_four_rests": n["four_back_turned_doubt-plain"][1] > 0,
        "E8_mishearing_is_the_cause": n["alike_back_first_told-plain"][1] > 0,
        "E9_no_worse_when_mixed": min(n[f"{p}_mixed_first_doubt-plain"][1] for p in both) > -0.05,
    }
    return got, {**n, **count}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: [table(a.results / f"exp5_{part}_{b}") for part in PARTS] for b in ("a", "b")}
    sets["both"] = [joined(x, y) for x, y in zip(sets["a"], sets["b"], strict=True)]
    judged = {b: lines(*t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in MAIN)
    got = {"doubting_works_with_four": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
