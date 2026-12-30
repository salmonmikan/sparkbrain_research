"""The pass lines of notes/exp9_plan_20261230.md, applied to the summaries.

python research/similar-stimuli/code/judge9.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "holds_on_to_the_old": ("P1_old_longer", "P2_new_later"),
    "learns_it_in_the_end": ("E1_new_well_ahead", "E2_as_much_new", "E3_others_unharmed"),
    "a_top_lets_go": ("C1_old_sooner_gone", "C2_gone_still_kept", "C3_little_lost", "C4_no_cost"),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    held, late = s["turn: proven-second"], s["proven_turn"]
    top, cap_gone = s["turn: cap-proven"], s["swap: cap-proven"]
    return {
        "P1_old_longer": held["old_early"][0] >= 0.10 and held["old_early"][1] > 0,
        "P2_new_later": held["new_early"][0] <= -0.03 and held["new_early"][2] < 0,
        "E1_new_well_ahead": late["right_late"][1] >= 0.30,
        "E2_as_much_new": held["new_late"][1] >= -0.08,
        "E3_others_unharmed": held["same_late"][1] >= -0.08,
        "C1_old_sooner_gone": top["old_early"][0] <= -0.08 and top["old_early"][2] < 0,
        "C2_gone_still_kept": s["swap: cap-second"]["gone_soon"][0] >= 0.05
        and s["swap: cap-second"]["gone_soon"][1] > 0,
        "C3_little_lost": cap_gone["gone_soon"][1] >= -0.10,
        "C4_no_cost": min(top["new_late"][1], top["same_late"][1]) >= -0.08
        and cap_gone["wrong_end_coming"][2] <= 0.05,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp9_{b}/summary.json").read_text())) for b in ("a", "b")
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
