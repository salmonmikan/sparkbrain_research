"""The pass lines of notes/exp11_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge11.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge3 import Table
from run import boot  # research/rule-reversal/code
from slips import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]
MAIN = ("R1", "R2", "R3")  # together: yes
EACH = ("R1", "R2")  # met in both blocks; the others: both blocks together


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
    for one, two in (("found", "blind"), ("found", "told"), ("still", "found"), ("calm", "found")):
        for k in t[one]:
            if k in t[two]:
                n[f"{k}_{one}-{two}"] = boot(t[one][k] - t[two][k])
    for arm in ("found", "calm"):
        for k in ("turn_4", "stay_5"):
            n[f"{k}_{arm}-best"] = boot(t[arm][k] - t[arm][f"best_{k}"])
    got = {
        "R1_every_scene_gets_a_seat": n["found_all_four"][0] >= 0.80,
        "R2_it_finds_the_scene": n["found_turn_4"][0] >= 0.60,
        "R3_and_then_chooses_better": n["turn_first_5_found-blind"][1] > 0,
        "R4_near_the_best_guess": n["turn_4_found-best"][1] >= -0.10,
        "R5_near_being_told": n["turn_first_5_found-told"][1] >= -0.10,
        "R6_slips_do_harm": n["turn_first_5_still-found"][1] > 0,
        "R7_twice_against_it_helps": n["turn_4_calm-found"][1] > 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp11_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["a"][k] and blocks["b"][k] if k[:2] in EACH else blocks["both"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"scenes_are_found_and_used_in_spite_of_slips": all(final[k] for k in final
                                                                          if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
