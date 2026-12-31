"""Do the fields come up more, or mix less? Looked at after the main run of unmixed.py.

    python research/spontaneous-recall/code/unmixed_where.py --out DIR --root .../exp8/main

Reads the raw.npz of unmixed.py; no field runs again. Over all fields under each growth rule:

  both, clean        fields in which both orders come up; in which they do so unmixed
  clean_among_both   the second as a share of the first
  unmixed_among_up   of the orders that come up, the share with few mixed runs
  mixed_per_own      mixed runs for one run in a taught order
  one_unmixed        orders that come up unmixed, whatever the other order does

*_over_none: the difference between the rules per wiring, mean and t interval. clean_at_*: with
another limit on mixed runs per own run; clean_from_*: with another line for coming up. wirings:
in how many wirings a share is higher, lower and the same under "two".
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import late
import numpy as np
import unmixed
from late import UP, amount, order, two, two_recall

LIMITS, LINES = (0.25, 0.75, 1.0), (3, 12)


def fields(raw: dict[str, Any]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per rule: own and mixed runs a minute, (field, order)."""
    own, mixed = late.per_minute(raw, unmixed.ARMS)
    at = {m: [unmixed.ARMS.index((p, m)) for p in two.PAIRS] for m in unmixed.MODES}
    return {m: (own[x].reshape(-1, 2), mixed[x].reshape(-1, 2)) for m, x in at.items()}


def good(own: np.ndarray, mixed: np.ndarray, up: float = UP, limit: float = two_recall.CLEAN):
    """(field, order): comes up, and has few mixed runs."""
    return (own >= up) & (mixed <= limit * own)


def look(wirings: list[dict[str, tuple[np.ndarray, np.ndarray]]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings_read": len(wirings)}
    for m in unmixed.MODES:
        own, mixed = (np.concatenate([w[m][i] for w in wirings]) for i in (0, 1))
        up, fine = own >= UP, good(own, mixed)
        found = {
            "both": up.all(1).mean(),
            "clean": fine.all(1).mean(),
            "clean_among_both": fine.all(1).sum() / max(up.all(1).sum(), 1),
            "unmixed_among_up": fine.sum() / max(up.sum(), 1),
            "mixed_per_own": mixed.sum() / max(own.sum(), 1),
            "one_unmixed": fine.mean(),
        }
        out |= {f"{k}_{m}": round(float(v), 4) for k, v in found.items()}

    def gap(share: Any) -> np.ndarray:
        return np.array([share(*w["two"]) - share(*w["none"]) for w in wirings])

    def clean(up: float, limit: float) -> Any:
        return lambda own, mixed: good(own, mixed, up, limit).all(1).mean()

    shares = {"one_unmixed_over_none": lambda own, mixed: good(own, mixed).mean()}
    shares |= {f"clean_at_{c}_over_none": clean(UP, c) for c in LIMITS}
    shares |= {f"clean_from_{u}_over_none": clean(u, two_recall.CLEAN) for u in LINES}
    out |= {k: amount.interval(gap(f), unmixed.LEVEL) for k, f in shares.items()}
    counted = {"clean": clean(UP, two_recall.CLEAN), "up": lambda own, _: (own >= UP).mean()}
    for k, f in counted.items():
        d = gap(f)
        out[f"wirings_{k}"] = [int((d > 0).sum()), int((d < 0).sum()), int((d == 0).sum())]
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="directory of the main run")
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    dirs = [d for d in dirs if json.loads((d / "summary.json").read_text())["usable"]]
    wirings = []
    for d in dirs:
        with np.load(d / "raw.npz") as z:
            wirings.append(fields(dict(z)))
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = "python research/spontaneous-recall/code/unmixed_where.py"
    command += f" --out {shown(a.out)} --root {shown(a.root)}"
    config = {"up": UP, "clean": two_recall.CLEAN, "level": unmixed.LEVEL}
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": []}
    raw = [f"{shown(d)}/raw.npz" for d in dirs]
    order.record(a.out, look(wirings), extra | {"config": config, "raw": raw})


if __name__ == "__main__":
    main()
