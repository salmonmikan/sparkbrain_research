"""The pass lines of notes/exp6_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge6.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "longer": ("L1_gone_2_5min", "L2_gone_5min"),
    "many": ("M1_recall_of_twelve",),
    "no_cost": ("S1_mixups", "S2_unknown_cues", "S3_new_learned", "S4_number", "S5_no_runaway"),
    "whose": ("W1_not_by_lot", "W2_not_just_softer"),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    add, swap = s["proven_add-second_add"], s["proven_swap-second_swap"]
    lot, soft = s["proven_swap-lot_swap"], s["proven_swap-soft_swap"]
    lives = {p: (s[f"proven_{p}"], s[f"second_{p}"]) for p in ("add", "swap")}
    return {
        "L1_gone_2_5min": swap["small_gone_1"][0] >= 0.10 and swap["small_gone_1"][1] > 0,
        "L2_gone_5min": swap["small_gone_2"][0] >= 0.10 and swap["small_gone_2"][1] > 0,
        "M1_recall_of_twelve": add["small_end_coming"][0] >= 0.05
        and add["small_end_coming"][1] > 0,
        "S1_mixups": all(
            x["wrong_end_coming"][0] <= 0.02 and x["wrong_end_coming"][2] <= 0.05
            for x in (add, swap)
        ),
        "S2_unknown_cues": all(x["foil"][0] <= 0.05 for x in (add, swap)),
        "S3_new_learned": all(x["small_young_late"][0] >= -0.05 for x in (add, swap)),
        "S4_number": all(x["alive_end"][0] <= 1.10 * y["alive_end"][0] for x, y in lives.values()),
        "S5_no_runaway": all(
            x["max_hz_ever"] <= 50 and abs(x["hz"][0] / y["hz"][0] - 1) <= 0.10
            for x, y in lives.values()
        ),
        "W1_not_by_lot": lot["gone_soon"][1] > 0,
        "W2_not_just_softer": soft["gone_soon"][1] > 0,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp6_{b}/summary.json").read_text())) for b in ("a", "b")
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
