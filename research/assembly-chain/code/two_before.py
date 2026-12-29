"""How often did each end come on after a poke before anything was taught?

    python research/assembly-chain/code/two_before.py --out DIR --root results/exp9

Looked at after the main run, from the raw data two.py kept: the same wirings, places and window.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import amount
import numpy as np
import order
import two


def wiring(d: Path) -> dict[str, float]:
    who = json.loads((d / "summary.json").read_text())["place_assembly"]
    with np.load(d / "raw.npz") as z:
        raw = {k: z[k] for k in ("before_events", "owner", "seeds")}
    on = two.came_on(raw["before_events"], 0, len(two.NAMES) + 1, raw)
    on = on[..., two.REACH_MS[0] : two.REACH_MS[1]].any(-1).mean((0, 2))
    ends = [who["B"], who["D"]]
    starts = [1 + two.NAMES.index(p) for p in "AC"]
    return {
        "poked": round(float(on[np.ix_(starts, ends)].mean()), 4),
        "rest": round(float(on[0, ends].mean()), 4),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    known = [json.loads((d / "summary.json").read_text()) for d in dirs]
    pairs = [(d, s) for d, s in zip(dirs, known, strict=True) if s["usable"]]
    rows = [{"topology": s["topology"], **wiring(d)} for d, s in pairs]

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows])

    summary = {"wirings": len(rows)}
    summary |= {f"before_{k}": amount.interval(col(k), 0.95) for k in ("poked", "rest")}
    summary["before_gain"] = amount.interval(col("poked") - col("rest"), 0.95)
    for t in ("separate_grow", "shared_grow"):
        other = np.array([s[f"other_{t}"][0] for _, s in pairs])
        gain = other - np.array([s[f"rest_{t}"][0] for _, s in pairs])
        summary[f"other_gain_{t}"] = amount.interval(gain, 0.95)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "wirings.json").write_text(json.dumps(rows, indent=1) + "\n")
    shown = order.exp1.shown
    extra = {
        "command": f"python research/assembly-chain/code/two_before.py --out {shown(a.out)} "
        f"--root {shown(a.root)}",
        "raw": [shown(d / "raw.npz") for d, _ in pairs],
        "seeds": list(range(*two.SEEDS)),
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
