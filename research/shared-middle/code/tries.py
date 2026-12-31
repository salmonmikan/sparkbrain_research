"""The small tries of halves.py, wide.py and once.py beside experiment 3, wiring by wiring.

    python research/shared-middle/code/tries.py research/shared-middle/results/tries3

Exploration on wirings that were already used: means with ± 1.96 standard errors, no verdict.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

EXP3 = Path(__file__).resolve().parents[1] / "results" / "exp3"
KINDS = {"exp3": ("none", "pair", "placed"), "halves": ("out", "ears", "two")}
KINDS |= {"wide": ("thin", "zone", "fired"), "once": ("once", "same")}


def show(x: np.ndarray) -> str:
    half = 1.96 * x.std(ddof=1) / len(x) ** 0.5
    return f"{100 * x.mean():6.1f} ± {100 * half:3.1f}"


def main(root: Path) -> None:
    where = {k: EXP3 if name == "exp3" else root / name for name in KINDS for k in KINDS[name]}
    used = [
        p.parent.name
        for p in sorted(EXP3.glob("topology*/summary.json"))
        if json.loads(p.read_text())["usable"]
    ]
    got = {
        k: [json.loads((d / t / "summary.json").read_text()) for t in used]
        for k, d in where.items()
        if (d / used[-1] / "summary.json").exists()
    }
    lead = {k: np.array([r[f"lead_both_{k}"][0] for r in rows]) for k, rows in got.items()}
    print(
        f"{len(used)} wirings, points: own, other, lead, by the cells | lead - none, pair, placed"
    )
    for k, rows in got.items():
        own, other, off = (
            np.array([r[f"{q}_{k}"][0] for r in rows])
            for q in ("own_both", "other_both", "lead_off")
        )
        line = [f"{100 * own.mean():5.1f} {100 * other.mean():5.1f}", show(lead[k])]
        line += [show(lead[k] - off), "|"]
        line += [show(lead[k] - lead[o]) for o in ("none", "pair", "placed")]
        more = int((lead[k] > lead["none"]).sum())
        passes = sum(r[f"passes_{k}"] for r in rows)
        print(f"{k:7}", *line, f"above none in {more}, passes in {passes}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
