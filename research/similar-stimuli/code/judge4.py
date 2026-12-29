"""The pass lines of notes/exp4_plan_20261229.md, applied to the summaries.

python research/similar-stimuli/code/judge4.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
PAIRS = 4


def block(varied: dict[str, Any], long: dict[str, Any], hour: dict[str, Any]) -> dict[str, bool]:
    two, half, hourly = varied["second-narrow"], long["second-narrow"], hour["second"]
    me, none = long["second"], long["never"]
    return {
        "S1_recall_kept": two["right_small"][0] >= -0.05 and two["right_small"][1] >= -0.10,
        "S1_recall_kept_long": half["right_small"][0] >= -0.05,
        "S2_recall_back": varied["second-gather"]["right_small"][1] > 0,
        "S2_recall_back_long": long["second-gather"]["right_small"][1] > 0,
        "S3_few": me["alive_end"][0] <= 3 * PAIRS and half["alive_end"][2] < 0,
        "S3_stops": hourly["alive_last5"][0] <= 1.05 * hourly["alive_25to30"][0],
        "S4_no_more_mixups": two["twin_wrong"][0] <= 0.05,
        "S4_no_more_mixups_long": half["twin_wrong"][0] <= 0.05,
        "S5_limit_needed": long["second-many"]["alive_end"][2] < 0,
        "S6_below_50": me["alive_ever_most"] < 50,
        "S6_no_runaway": me["hz_ever_most"] <= 50 and abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def read(part: str, b: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp4_{part}_{b}/summary.json").read_text())

    blocks = {b: block(*(read(x, b) for x in ("varied", "long", "hour"))) for b in ("a", "b")}
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    text = json.dumps({"both_blocks": both, "yes": all(both.values()), "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
