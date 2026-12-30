"""The pass lines of notes/exp8_plan_20261230.md, applied to the summaries.

python research/similar-stimuli/code/judge8.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "falls_again": ("F1_add_below_few",),
    "helps": ("H1_recall_up", "H2_no_more_mixing", "H3_few_kept"),
    "entries_pay": ("W1_entries_narrower",),
    "holding_is_not_the_half": ("U1_little_back",),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    fall = s["all: add-few"]["small_settled"]
    add, few = s["add: alike-all"], s["few: alike-all"]
    return {
        "F1_add_below_few": fall[0] <= -0.05 and fall[2] < 0,
        "H1_recall_up": add["small_settled"][0] >= 0.03 and add["small_settled"][1] > 0,
        "H2_no_more_mixing": add["wrong_settled"][2] <= 0.05,
        "H3_few_kept": few["small_settled"][1] >= -0.05,
        "W1_entries_narrower": add["left_widest"][0] <= -0.04 and add["left_widest"][2] < 0,
        "U1_little_back": s["all: cut"]["cut_unheld"][2] <= 0.06,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp8_{b}/summary.json").read_text())) for b in ("a", "b")
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
