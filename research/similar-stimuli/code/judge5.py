"""The pass lines of notes/exp5_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge5.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "learned": ("N1_new_learned_add", "N1_new_learned_swap", "N2_new_stay_add"),
    "kept": ("K1_first_kept", "K2_no_more_mixups"),
    "number": ("C1_few_each_add", "C2_follows_swap", "C3_no_runaway"),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    add, swap, few, never = (s[k] for k in ("second_add", "second_swap", "second_few", "never_add"))
    beside = s["second_add-second_few"]
    level = never["hz"][0]
    return {
        "N1_new_learned_add": add["late_less_first"][0] >= -0.10,
        "N1_new_learned_swap": swap["late_less_first"][0] >= -0.10,
        "N2_new_stay_add": add["late_end_less_young"][0] >= -0.05,
        "K1_first_kept": beside["small_end_first"][0] >= -0.05
        and beside["small_end_first"][1] >= -0.10,
        "K2_no_more_mixups": beside["wrong_end_first"][0] <= 0.05,
        "C1_few_each_add": add["alive_each"][0] <= 3,
        "C2_follows_swap": swap["alive_each"][0] <= 3,
        "C3_no_runaway": all(
            x["max_hz_ever"] <= 50 and abs(x["hz"][0] / level - 1) <= 0.10 for x in (add, swap, few)
        ),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp5_{b}/summary.json").read_text())) for b in ("a", "b")
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
