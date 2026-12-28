"""The pass lines of notes/exp1_plan_20261229.md, applied to the summaries.

python research/rule-reversal/code/judge.py [--results DIR] [--out OUT]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]


def lines(long: dict[str, Any], brief: dict[str, Any]) -> dict[str, bool]:
    me, over, none = long["own"], long["own-overwrite"], long["own-never"]
    turned, back = "2_160", "3_160"
    same = [long["own-add"][f"{k}_{at}"] for k in ("old", "new") for at in (turned, back)]
    return {
        "T1_old_survives": me[f"old_{turned}"][0] >= 0.75
        and over[f"old_{turned}"][1] > 0
        and none[f"old_{turned}"][1] > 0,
        "T2_new_gets_in": me[f"new_{turned}"][0] >= 0.75 and none[f"new_{turned}"][1] > 0,
        "T3_both_after_return": me[f"old_{back}"][0] >= 0.75
        and me[f"new_{back}"][0] >= 0.75
        and over[f"new_{back}"][1] > 0,
        "T4_fewer_rounds": me["fewer_rounds"][1] > 0,
        "T5_birth_not_needed": all(lo >= -0.15 and hi <= 0.15 for _, lo, hi in same),
        "T6_tells_which_now": me[f"newfirst_{turned}"][1] > 0.5 and me[f"newfirst_{back}"][2] < 0.5,
        "T7_conflict_does_not_speed_forgetting": brief["own-gone"]["old_fading"][1] > -0.10,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def read(name: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp1_{name}" / "summary.json").read_text())

    blocks = {b: lines(read(f"long_{b}"), read(f"brief_{b}")) for b in ("a", "b")}
    both = {k: blocks["a"][k] and blocks["b"][k] for k in blocks["a"]}
    yes = all(v for k, v in both.items() if k[:2] in ("T1", "T2", "T3"))
    text = json.dumps({"both_survive": yes, "both_blocks": both, "blocks": blocks}, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
