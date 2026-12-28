"""The pass lines of notes/exp1_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]


def block(read: Callable[[str], dict[str, Any]]) -> dict[str, bool]:
    same, varied, long = read("same"), read("varied"), read("long")
    me, none = long["alike"], long["never"]
    return {
        "R1_recalled": same["alike"]["right_small"][0] >= 0.75
        and same["alike-own"]["right_small"][1] > 0,
        "R2_foils": same["alike-never"]["foil"][0] <= 0.10,
        "R2_twins": same["alike-own"]["twin_wrong"][0] <= 0.10,
        "R3_few": varied["alike"]["alive_end"][0] <= 8 and varied["alike-own"]["alive_end"][2] < 0,
        "R3_settles": me["alive_last5"][0] <= 1.25 * me["alive_10to15"][0],
        "R3_below_50": me["alive_ever_most"] < 50,
        "R3_no_runaway": me["hz_ever_most"] <= 50 and abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def reader(b: str) -> Callable[[str], dict[str, Any]]:
        return lambda part: json.loads((a.results / f"exp1_{part}_{b}/summary.json").read_text())

    blocks = {b: block(reader(b)) for b in ("a", "b")}
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    text = json.dumps({"both_blocks": both, "yes": all(both.values()), "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
