"""The pass lines of notes/exp1_plan_20261230.md, applied to the raw rows.

python research/context-in-field/code/judge1.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from exp1 import quantities
from run import boot  # research/rule-reversal/code

HERE = Path(__file__).resolve().parents[1]
Table = dict[str, dict[str, np.ndarray]]


def table(folder: Path) -> Table:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        rows = sorted((json.loads(x) for x in f), key=lambda r: r["seed"])
    got: Table = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [quantities(r) for r in rows if r["arm"] == arm]
        got[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    return got


def lines(t: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    me = t["ring"]
    n = {k: boot(me[k]) for k in ("first_end", "least_end", "here_end", "first_cut", "here_cut",
                                  "first_swap", "first_end_60000", "right_end_60000", "right_end",
                                  "stood", "alive_80", "alive_end", "does_all_end")}  # fmt: skip
    for arm in ("table", "none", "blind", "near6", "near14"):
        n[f"first_{arm}"] = boot(t[arm]["first_end"])
        n[f"least_{arm}"] = boot(t[arm]["least_end"])
        n[f"alive_{arm}"] = boot(t[arm]["alive_end"])
        n[f"first_ring-{arm}"] = boot(me["first_end"] - t[arm]["first_end"])
    n["first_ring-cut"] = boot(me["first_end"] - me["first_cut"])
    n["alive_grows"] = boot(me["alive_end"] - me["alive_80"])
    got = {
        "F1_both_kept": n["least_end"][0] >= 0.75,
        "F2_right_one": n["first_end"][0] >= 0.75
        and min(n["first_ring-none"][1], n["first_ring-blind"][1]) > 0,
        "F3_firing_decides": n["first_ring-cut"][1] > 0 and n["first_swap"][2] < 0.5,
        "F4_no_more_units": n["alive_end"][0] <= 12 and n["alive_grows"][2] <= 1.0,
        "F5_lasts_a_minute": n["first_end_60000"][0] >= 0.65 and n["first_end_60000"][1] > 0.5,
        "F6_not_far_below_the_table": n["first_ring-table"][1] >= -0.15,
        "F7_better_than_near": min(n["first_ring-near6"][1], n["first_ring-near14"][1]) > 0,
        "F8_most_wirings": n["does_all_end"][0] > 0.5,
        "N_near6_is_enough": n["first_near6"][0] >= 0.75 and n["least_near6"][0] >= 0.75,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks, numbers = {}, {}
    for b in ("a", "b"):
        blocks[b], numbers[b] = lines(table(a.results / f"exp1_{b}"))
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = all(v for k, v in both.items() if k[:2] in ("F1", "F2", "F3", "F4"))
    text = json.dumps({"field_holds_the_scene": yes, "both_blocks": both, "blocks": blocks,
                       "numbers": numbers}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
