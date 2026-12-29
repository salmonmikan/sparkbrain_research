"""The pass lines of notes/exp2_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge2.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]


def block(varied: dict[str, Any], long: dict[str, Any]) -> dict[str, bool]:
    two, half = varied["narrow-alike"], long["narrow-alike"]
    me, none = long["narrow"], long["never"]
    return {
        "N1_fewer_mixups": two["twin_wrong"][2] < 0
        and varied["narrow-own"]["twin_wrong"][0] <= 0.10,
        "N2_still_recalled": two["right_small"][0] >= -0.05 and two["right_small"][1] >= -0.10,
        "N2_twins_recalled": two["twin_right"][0] >= -0.10,
        "N3_the_one_that_was_wrong": varied["narrow-any"]["twin_wrong"][2] < 0,
        "N4_not_more": two["alive_end"][0] <= 1,
        "N5_fewer_mixups": half["twin_wrong"][2] < 0,
        "N5_still_recalled": half["right_small"][0] >= -0.05,
        "N5_settles": me["alive_last5"][0] <= 1.25 * me["alive_10to15"][0],
        "N5_below_50": me["alive_ever_most"] < 50,
        "N5_no_runaway": me["hz_ever_most"] <= 50 and abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def read(part: str, b: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp2_{part}_{b}/summary.json").read_text())

    blocks = {b: block(read("varied", b), read("long", b)) for b in ("a", "b")}
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    text = json.dumps({"both_blocks": both, "yes": all(both.values()), "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
