"""Experiment 17, looked at afterwards (not in the plan): why part 1 is missed so often.

Reads the first 32 usable wirings' summary.json.  For each kind of field it counts the wirings that
would meet part 1, and both parts, if the "ordered" line asked only for a direction above one half
(leaving out the comparison with swapped names), and how far the direction is from the swapped one.
This says nothing about whether the lines were met: that is in results/exp17/across/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import both
import numpy as np
import order


def later(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings": len(rows)}
    for kind in both.KINDS:
        cells = [[r[f"part1_{kind}_{arm}"] for arm in both.STARTS] for r in rows]
        half = [all(c["order"][1] > 0.5 for c in x) for x in cells]
        rest = [all(c["met"][k] for c in x for k in both.LINES if k != "ordered") for x in cells]
        one = [h and r for h, r in zip(half, rest, strict=True)]
        out[f"half_{kind}"] = sum(half)
        out[f"first_half_{kind}"] = sum(one)
        out[f"both_half_{kind}"] = sum(
            o and r[f"second_{kind}"] for o, r in zip(one, rows, strict=True)
        )
        flat = [c for x in cells for c in x]
        real, null = (np.array([f(c) for c in flat]) for f in (_real, _swapped))
        met = np.array([c["met"]["ordered"] for c in flat])
        out[f"pokes_met_{kind}"] = int(met.sum())
        out[f"pokes_above_{kind}"] = int((real > null).sum())
        out[f"gap_{kind}"] = round(float((real - null).mean()), 4)
        low = np.array([c["order"][1] for c in flat])
        out[f"half_width_{kind}"] = round(float((real - low).mean()), 4)
    return out


def _real(cell: dict[str, Any]) -> float:
    return cell["order"][0]


def _swapped(cell: dict[str, Any]) -> float:
    return cell["order_null"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--across", type=Path, required=True)
    a = p.parse_args()
    files = sorted(a.across.glob("topology*/summary.json"))
    rows = [r for r in (json.loads(f.read_text()) for f in files) if r["usable"]][: both.NEEDED]
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    script = "research/assembly-chain/code/both_later.py"
    extra = {
        "command": f"python {script} --out {shown(a.out)} --across {shown(a.across)}",
        "raw": [f"{shown(f)}" for f in files],
        "seeds": [],
        "config": {"after_the_fact": True},
    }
    summary = later(rows)
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
