"""The pass lines of notes/exp10_plan_20261231.md, applied to the summaries.

python research/similar-stimuli/code/judge10.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
QUESTIONS = {
    "keeps_apart_one": ("A_one_clean", "A_one_sure"),
    "keeps_apart_pairs": ("A_pairs_clean", "A_pairs_sure"),
    "keeps_apart_all": ("A_all_clean", "A_all_sure"),
    "because_it_narrows": ("N1_all_fewer", "N2_pairs_fewer"),
    "at_a_price": ("K1_all_recall_less", "K2_all_less_than_open"),
    "one_twin_is_harder_than_three": ("W1_mixed_more", "W2_shared_kept_more"),
}


def block(s: dict[str, Any]) -> dict[str, bool]:
    def up(cell: str, key: str, by: float) -> bool:
        return s[cell][key][0] >= by and s[cell][key][1] > 0

    def down(cell: str, key: str, by: float) -> bool:
        return s[cell][key][0] <= -by and s[cell][key][2] < 0

    apart = {}
    for x in ("one", "pairs", "all"):
        apart[f"A_{x}_clean"] = s[f"cap_{x}"]["clean_gap_late"][1] >= 0.50
        apart[f"A_{x}_sure"] = s[f"cap_{x}"]["sure_gap_late"][1] >= 0.35
    return {
        **apart,
        "N1_all_fewer": down("all: cap-open", "clean_near_late", 0.30),
        "N2_pairs_fewer": down("pairs: cap-open", "clean_near_late", 0.10),
        "K1_all_recall_less": down("cap: all-far", "sure_right_late", 0.08),
        "K2_all_less_than_open": down("all: cap-open", "sure_right_late", 0.05),
        "W1_mixed_more": up("cap: pairs-all", "clean_near_late", 0.05),
        "W2_shared_kept_more": up("cap: pairs-all", "kept_shared", 0.15),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    blocks = {
        b: block(json.loads((a.results / f"exp10_{b}/summary.json").read_text())) for b in "ab"
    }
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = {q: all(both[k] for k in lines) for q, lines in QUESTIONS.items()}
    text = json.dumps({"both_blocks": both, "yes": yes, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
