"""The pass lines of notes/exp8_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge3 import Table
from run import boot  # research/rule-reversal/code
from savings import ARMS, quantities

HERE = Path(__file__).resolve().parents[1]
MAIN = ("N1", "N2", "N3")  # together: the answer to the first question
EACH = ("N1", "N2")  # met in both blocks; the others: both blocks together
SHOWN = ("early", "late", "at0", "at1", "at2", "at4", "at8", "at16", "end0", "within",
         "alive")  # fmt: skip


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in ARMS:
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        keys = set.intersection(*(set(m) for m in mine))  # a scene may come fewer than 24 times
        got[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0] if k in keys}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    n = {f"{arm}_{k}": boot(x) for arm, q in t.items() for k, x in q.items()}
    ahead = {}
    for arm in ("back", "kept"):
        one, new = t[arm], t[f"{arm}_new"]
        for k in SHOWN:
            if k in one and k in new:
                n[f"{k}_{arm}-new"] = boot(one[k] - new[k])
        ahead[arm] = one["early"] - new["early"]
        n[f"end0_no_3_{arm}-as_is"] = boot(one["end0_no_3"] - one["end0"])
        n[f"end0_no_old_{arm}-as_is"] = boot(one["end0_no_old"] - one["end0"])
    n["head_start_kept-back"] = boot(ahead["kept"] - ahead["back"])
    got = {
        "N1_it_gets_the_same_seat_back": n["back_same_seat"][0] >= 0.75,
        "N2_its_sparks_were_still_there": n["back_left"][0] >= 0.90,
        "N3_and_they_are_used_again": n["end0_no_old_back-as_is"][2] < 0,
        "N4_sooner_than_a_new_scene": n["early_back-new"][1] > 0,
        "N5_better_later_too": n["late_back-new"][1] > 0,
        "N6_losing_the_seat_costs": n["head_start_kept-back"][1] > 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp8_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([sets["a"][arm][k], sets["b"][arm][k]])
                          for k in q if k in sets["b"][arm]}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["a"][k] and blocks["b"][k] if k[:2] in EACH else blocks["both"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"the_memory_outlives_the_seat": all(final[k] for k in final
                                                           if k[:2] in MAIN),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
