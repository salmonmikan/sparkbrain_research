"""The pass lines of notes/exp1_plan_20261228.md and exp1b_plan, applied to the summaries.

python research/surprise-birth/code/judge.py --out OUT [--results DIR]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
WIRINGS = ("wire_active", "wire_now", "wire_random")


def three(s: dict[str, Any]) -> dict[str, bool]:
    now = s["surprise"]
    return {
        "J1": s["surprise-never"]["new_B"][1] > 0.10 and now["new_B"][0] >= 0.75,
        "J2": now["old_B"][0] >= 0.75 and s["surprise-quiet"]["old_B"][1] >= -0.10,
        "J3": s["surprise-picked"]["new_B"][1] > 0 and s["surprise-moment"]["new_B"][1] > 0,
    }


def block(s: dict[str, Any]) -> dict[str, bool]:
    j = three(s)
    j["J4"] = all(s[f"surprise-{w}"][k][1] > 0 for w in WIRINGS for k in ("old_B", "new_B"))
    j["J6"] = j["J2"] and s["surprise-never"]["branch_B"][1] > 0
    return j


def growth(s: dict[str, Any]) -> dict[str, bool]:
    me, none = s["surprise"], s["never"]
    return {
        "J5_settles": me["alive_25to30"][0] <= 1.25 * me["alive_10to15"][0],
        "J5_below_50": me["alive_most"] < 50,
        "J5_no_runaway": me["max_hz"] <= 50,
        "J5_same_rate": abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def after(s: dict[str, Any]) -> dict[str, bool]:
    once = s["surprise-every_once"]["new_B"]
    return {
        "K1": once[1] > 0,
        "K1_not_needed": once[1] <= 0 and once[2] <= 0.10,
        "K2": s["surprise-picked_once"]["new_B"][1] > 0,
        "K3": s["twin-picked_many"]["new_B"][1] > 0,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()

    def read(name: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp1_{name}" / "summary.json").read_text())

    blocks = {b: block(read(b)) for b in ("a", "b")}
    grown = growth(read("long"))
    both = {j: blocks["a"][j] and blocks["b"][j] for j in blocks["a"]}
    both["J5"] = all(grown.values())
    out = {
        "both_blocks": dict(sorted(both.items())),
        "yes": all(both[j] for j in ("J1", "J2", "J3", "J5")),
        "blocks": blocks,
        "growth": grown,
        "after": {b: after(read(f"after_{b}")) for b in ("a", "b")},
        "elsewhere": {
            n: three(read(n)) for n in ("wiring7", "wiring11", "wiring23", "forget1", "idle1")
        },
    }
    text = json.dumps(out, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
