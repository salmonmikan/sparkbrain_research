"""The pass lines of notes/exp7_plan_20261230.md, applied to the summaries.

python research/similar-stimuli/code/judge7.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "falls_again": ("F1_add_below_few",),
    "rarer": ("G1_rarer_lowers",),
    "others": ("M1_others_lower",),
    "not_empty_time": ("K1_filled_below_empty",),
    "not_kinds": ("K2_one_kind_like_eight",),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    d = {k: s[f"mean: {k}"]["small_settled"] for k in ("both", "rarer", "more", "filled", "kinds")}

    def below(x: list[float], line: float) -> bool:
        return x[0] <= line and x[2] < 0

    return {
        "F1_add_below_few": below(d["both"], -0.05),
        "G1_rarer_lowers": below(d["rarer"], -0.03),
        "M1_others_lower": below(d["more"], -0.03),
        "K1_filled_below_empty": below(d["filled"], -0.03),
        "K2_one_kind_like_eight": d["kinds"][1] >= -0.05 and d["kinds"][2] <= 0.05,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp7_{b}/summary.json").read_text())) for b in ("a", "b")
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
