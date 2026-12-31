"""The pass lines of notes/exp12_plan_20261231.md, applied to the raw rows.

python research/context-in-field/code/judge12.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from judge3 import Table
from mended import ARMS, quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
MAIN = ("S1", "S2", "S3", "S4")  # together: yes
SLIPS = ("S6", "S7", "S8")  # together: yes, with slips too
EACH = ("S1", "S2", "S3", "S6", "S7")  # met in both blocks; the others: both blocks together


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
    for one, two in (("give", "blind"), ("give", "mended"), ("mended", "found"),
                     ("give_slip", "mended_slip")):  # fmt: skip
        for k in t[one]:
            if k in t[two]:
                n[f"{k}_{one}-{two}"] = boot(t[one][k] - t[two][k])
    got = {
        "S1_every_scene_gets_a_seat": n["give_all_four"][0] >= 0.80,
        "S2_it_finds_the_scene": n["give_turn_4"][0] >= 0.80,
        "S3_and_keeps_it": n["give_stay_5"][0] >= 0.90,
        "S4_and_then_chooses_better": n["turn_first_5_give-blind"][1] > 0,
        "S5_mending_keeps_scenes": n["lost_mended-found"][2] < 0,
        "S6_every_scene_gets_a_seat_with_slips": n["give_slip_all_four"][0] >= 0.80,
        "S7_it_finds_the_scene_with_slips": n["give_slip_turn_4"][0] >= 0.60,
        "S8_giving_back_helps_with_slips": n["turn_4_give_slip-mended_slip"][1] > 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    sets = {b: table(a.results / f"exp12_{b}") for b in ("a", "b")}
    sets["both"] = {arm: {k: np.concatenate([x, sets["b"][arm][k]]) for k, x in q.items()}
                    for arm, q in sets["a"].items()}  # fmt: skip
    judged = {b: lines(t) for b, t in sets.items()}
    blocks = {b: got for b, (got, _) in judged.items()}
    final = {k: blocks["a"][k] and blocks["b"][k] if k[:2] in EACH else blocks["both"][k]
             for k in blocks["both"]}  # fmt: skip
    text = json.dumps({"scenes_are_found_kept_and_used": all(final[k] for k in final
                                                             if k[:2] in MAIN),
                       "and_with_slips_too": all(final[k] for k in final if k[:2] in SLIPS),
                       "final": final, "blocks": blocks,
                       "numbers": {b: n for b, (_, n) in judged.items()}}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
