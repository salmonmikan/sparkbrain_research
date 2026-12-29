"""The pass lines of notes/exp4_plan_20261229.md, applied to the raw rows.

python research/rule-reversal/code/judge4.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
import numpy as np
from exp4 import quantities
from judge2 import HERE, Table, table
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]
PARTS = ("back", "mixed", "changed")
POOLED = ("D3", "D4", "D6", "D7")  # judged on both sets of wirings together


def joined(a: Table, b: Table) -> Table:
    return {arm: {k: np.concatenate([v, b[arm][k]]) for k, v in q.items() if k in b[arm]}
            for arm, q in a.items()}  # fmt: skip


def lines(back: Table, mixed: Table, changed: Table) -> tuple[dict[str, bool], dict[str, object]]:
    me, plain = back["doubt"], back["plain"]
    kept = ("here_160", "other_160", "here_end", "other_end")
    n = {f"{k}_{arm}": boot(back[arm][k]) for arm in back
         for k in (*kept, "first0_160", "first1_end", "back", "back_does")}  # fmt: skip
    n["back_doubt-plain"] = boot(me["back"] - plain["back"])
    n["back_told-plain"] = boot(back["told"]["back"] - plain["back"])
    n["back_told-doubt"] = boot(back["told"]["back"] - me["back"])
    often = (me["misheard"] >= 3) & (plain["misheard"] >= 3)
    if often.any():
        n["late_right_doubt-plain"] = boot((me["late_right"] - plain["late_right"])[often])
    n["mixed_doubt-plain"] = boot(mixed["doubt"]["first_end"] - mixed["plain"]["first_end"])
    for arm in changed:  # the lives' own rule is the old one here: the new one is the rest
        n[f"new_first_{arm}"] = boot(1 - changed[arm]["first_end"])
    n["new_first_doubt-never"] = boot(changed["never"]["first_end"] - changed["doubt"]["first_end"])
    got = {
        "D1_both_kept": min(n[f"{k}_doubt"][0] for k in kept) >= 0.75,
        "D2_right_one_first_when_back": n["back_doubt"][0] >= 0.70
        and min(n["first0_160_doubt"][1], n["first1_end_doubt"][1]) > 0.5,
        "D3_better_than_without": n["back_doubt-plain"][1] > 0,
        "D4_finds_the_scene": bool(often.any()) and n["late_right_doubt-plain"][1] > 0,
        "D5_most_wirings": n["back_does_doubt"][0] > 0.5,
        "D6_no_worse_when_mixed": n["mixed_doubt-plain"][1] > -0.05,
        "D7_mishearing_is_the_cause": n["back_told-plain"][1] > 0,
        "D8_still_learns_a_real_change": n["new_first_doubt"][0] >= 0.70,
    }
    return got, {**n, "wirings": len(often), "misheard_in": int(often.sum())}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: [table(a.results / f"exp4_{part}_{b}") for part in PARTS] for b in ("a", "b")}
    sets["both"] = [joined(x, y) for x, y in zip(sets["a"], sets["b"], strict=True)]
    judged = {b: lines(*t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["both"][k] if k[:2] in POOLED else blocks["a"][k] and blocks["b"][k]
             for k in blocks["both"]}  # fmt: skip
    yes = all(v for k, v in final.items() if k[:2] in ("D1", "D2", "D3"))
    got = {"doubting_steadies_it": yes, "final": final, "blocks": blocks,
           "numbers": {b: n for b, (_, n) in judged.items()}}  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
