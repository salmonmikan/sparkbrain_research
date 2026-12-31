"""The lines of notes/exp1_plan_20261231.md, read off a summary.json.

python research/runtime-endurance/code/judge.py research/runtime-endurance/results/exp1
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def lines(s: dict) -> dict[str, tuple[bool, str]]:
    p = s["parts"]

    def show(k: str, n: str) -> str:
        m, lo, hi = p[k][n]
        return f"{n} {m:.3f} [{lo:.3f}, {hi:.3f}]"

    low, high = s["hz_10min"]
    out = {
        "D1": (low >= 1 and high <= 20 and s["top_hz"] < 100,
               f"{low:.2f}-{high:.2f} Hz, top {s['top_hz']:.0f}"),
        "D2": (p["sparks"]["end/before"][2] < 1.10, show("sparks", "end/before")),
        "D3": (p["recall_B"]["quiet"][1] > 0.10, show("recall_B", "quiet")),
        "D4": (p["learn_now"]["late"][1] > 0.25 and p["learn_now"]["late-early"][1] > -0.15,
               show("learn_now", "late") + ", " + show("learn_now", "late-early")),
        "D5": (p["fresh_new-old"]["early"][1] > 0 and p["fresh_new-old"]["late"][1] > 0,
               show("fresh_new-old", "early") + ", " + show("fresh_new-old", "late")),
        "D6": (p["stuck"]["late"][2] < 0.5, show("stuck", "late")),
    }  # fmt: skip
    return out


if __name__ == "__main__":
    for arm, s in json.loads((Path(sys.argv[1]) / "summary.json").read_text()).items():
        for name, (met, text) in lines(s).items():
            print(f"{arm:7}{name} {'met    ' if met else 'NOT met'} {text}")
