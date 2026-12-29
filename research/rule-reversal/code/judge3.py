"""The pass lines of notes/exp3_plan_20261229.md, applied to the raw rows.

python research/rule-reversal/code/judge3.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import judge2
from exp3 import quantities
from judge2 import HERE, Table, table
from run import boot

judge2.quantities = quantities  # type: ignore[assignment]


def lines(mixed: Table, back: Table) -> tuple[dict[str, bool], dict[str, list[float]]]:
    me = mixed["scene"]
    n = {k: boot(me[k]) for k in ("here_end", "other_end", "first_end", "first_end_100",
                                  "first_end_10000", "first_end_60000", "first_16", "right_end",
                                  "right_end_60000", "does_all_end", "both_end")}  # fmt: skip
    for arm in ("own", "late", "blind", "once", "near"):
        n[f"first_{arm}"] = boot(mixed[arm]["first_end"])
        n[f"first_scene-{arm}"] = boot(me["first_end"] - mixed[arm]["first_end"])
    n["right_scene-once"] = boot(me["right_end"] - mixed["once"]["right_end"])
    n["here_near"] = boot(mixed["near"]["here_end"])
    for arm in ("own", "late", "scene"):
        n[f"back_{arm}"] = boot(back[arm]["first0_160"])
    n["back_scene-late"] = boot(back["scene"]["first0_160"] - back["late"]["first0_160"])
    n["back_stays"] = boot(back["scene"]["first1_160"])
    better = all(n[f"first_scene-{a}"][1] > 0 for a in ("own", "late", "blind"))
    got = {
        "S1_both_kept": min(n["here_end"][0], n["other_end"][0]) >= 0.75,
        "S2_right_one_first": n["first_end"][0] >= 0.70 and n["first_end"][1] > 0.5 and better,
        "S3_back_after_ten_minutes": n["back_scene"][1] > 0.5 and n["back_scene-late"][1] > 0,
        "S4_lasts_a_minute": n["first_end_60000"][0] >= 0.65 and n["first_end_60000"][1] > 0.5,
        "S5_after_16_visits": n["first_16"][0] >= 0.70,
        "S6_most_wirings": n["does_all_end"][0] > 0.5,
        "S7_three_touches_help": n["right_scene-once"][1] > 0,
        "S8_better_than_wiring_alone": n["first_scene-near"][1] > 0,
    }
    return got, n


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks, numbers = {}, {}
    for b in ("a", "b"):
        parts = (table(a.results / f"exp3_{part}_{b}") for part in ("mixed", "back"))
        blocks[b], numbers[b] = lines(*parts)
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = all(v for k, v in both.items() if k[:2] in ("S1", "S2", "S3"))
    got = {"uses_the_scene": yes, "both_blocks": both, "blocks": blocks, "numbers": numbers}
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
