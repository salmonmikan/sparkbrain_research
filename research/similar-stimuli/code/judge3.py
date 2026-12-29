"""The pass lines of notes/exp3_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge3.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
PAIRS = 4


def block(varied: dict[str, Any], long: dict[str, Any], hour: dict[str, Any]) -> dict[str, bool]:
    two, half, hourly = varied["gather-narrow"], long["gather-narrow"], hour["gather"]
    me, none = long["gather"], long["never"]
    return {
        "G1_few": me["alive_end"][0] <= 2 * PAIRS and half["alive_end"][2] < 0,
        "G1_stops": hourly["alive_last5"][0] <= 1.05 * hourly["alive_25to30"][0],
        "G2_fewer_mixups": varied["gather-alike"]["twin_wrong"][2] < 0
        and long["gather-alike"]["twin_wrong"][2] < 0,
        "G2_no_more_than_narrow": two["twin_wrong"][0] <= 0.05 and half["twin_wrong"][0] <= 0.05,
        "G3_still_recalled": two["right_small"][0] >= -0.05 and two["right_small"][1] >= -0.10,
        "G3_still_recalled_long": half["right_small"][0] >= -0.05,
        "G3_twins_recalled": two["twin_right"][0] >= -0.10,
        "G4_near_not_exact": long["gather-exact"]["alive_end"][2] < 0,
        "G5_narrowing_needed": varied["gather-gather_only"]["twin_wrong"][2] < 0,
        "G6_below_50": me["alive_ever_most"] < 50,
        "G6_no_runaway": me["hz_ever_most"] <= 50 and abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def read(part: str, b: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp3_{part}_{b}/summary.json").read_text())

    blocks = {b: block(*(read(x, b) for x in ("varied", "long", "hour"))) for b in ("a", "b")}
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    text = json.dumps({"both_blocks": both, "yes": all(both.values()), "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
