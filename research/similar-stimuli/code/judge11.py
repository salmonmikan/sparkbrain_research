"""The pass lines of notes/exp11_plan_20261231.md, applied to the summaries.

python research/similar-stimuli/code/judge11.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "own_stays": ("S1_own_stays",),
    "own_suffers": ("S2_own_less",),
    "twin_comes_along": ("I1_twin_clean", "I2_twin_sure"),
    "narrowing_helps_the_often_one_more": ("P1_often_fewer", "P2_rare_behind"),
    "shared_entries_stay_strong": ("W1_shared_kept",),
    "making_way_helps": ("F1_twin_less", "F2_gap_more"),
    "often_one_hardly_pays": ("F3_often_keeps",),
    "rare_twins_pay": ("K1_rare_recall_less",),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    def up(cell: str, key: str, by: float) -> bool:
        return s[cell][key][0] >= by and s[cell][key][1] > 0

    def down(cell: str, key: str, by: float) -> bool:
        return s[cell][key][0] <= -by and s[cell][key][2] < 0

    return {
        "S1_own_stays": s["cap_often"]["rare_clean_right_late"][1] >= 0.60,
        "S2_own_less": down("cap: often-rare", "rare_clean_right_late", 0.08),
        "I1_twin_clean": up("cap: often-rare", "rare_clean_near_late", 0.15),
        "I2_twin_sure": up("cap: often-rare", "rare_sure_near_late", 0.10),
        "P1_often_fewer": down("often: cap-open", "often_clean_near_late", 0.20),
        "P2_rare_behind": up("often: cap-open", "behind", 0.20),
        "W1_shared_kept": up("cap: often-rare", "often_kept_shared", 0.15),
        "F1_twin_less": down("often: shift-cap", "rare_clean_near_late", 0.10),
        "F2_gap_more": up("often: shift-cap", "rare_clean_gap_late", 0.08),
        "F3_often_keeps": s["often: shift-cap"]["often_clean_right_late"][1] >= -0.12,
        "K1_rare_recall_less": down("rare: shift-cap", "rare_clean_right_late", 0.08),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp11_{b}/summary.json").read_text())) for b in "ab"
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
