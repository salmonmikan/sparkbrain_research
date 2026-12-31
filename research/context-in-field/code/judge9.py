"""The pass lines of notes/exp9_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge9.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from clue import ARMS, quantities
from judge3 import Table
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
MAIN = ("P1", "P2", "P3")  # together: yes
EACH = ("P1", "P3")  # met in both blocks; the others: both blocks together


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in ARMS:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        got[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": boot(x) for arm, q in t.items() for k, x in q.items()}
    for other in ("deaf", "rash", "ring_told"):
        for k in t["clue"]:
            if k in t[other]:
                n[f"{k}_clue-{other}"] = boot(t["clue"][k] - t[other][k])
    got = {
        "P1_it_finds_the_scene": n["clue_dark_4"][0] >= 0.80,
        "P2_and_then_chooses_better": n["dark_first_5_clue-deaf"][1] > 0,
        "P3_no_false_turns": min(n["clue_lit_5"][0], n["clue_same_5"][0]) >= 0.95,
        "P4_no_harm_when_told": n["end_clue-deaf"][1] >= -0.05,
        "P5_wary_is_needed": n["dark_4_clue-rash"][1] > 0,
        "P6_near_being_told": n["dark_first_5_clue-ring_told"][1] >= -0.10,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp9_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["a"][k] and blocks["b"][k] if k[:2] in EACH else blocks["both"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"it_can_tell_from_what_happens": all(final[k] for k in final
                                                            if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
