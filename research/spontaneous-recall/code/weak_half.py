"""Do the orders that stay silent lack a connection on their way? Looked at after experiment 9.

    python research/spontaneous-recall/code/weak_half.py --out DIR --root .../exp9/main

Reads raw.npz and summary.json of longer.py; no field runs again. For each taught order of each
field: the summed weights from the start to the middle Assembly and from the middle to the end, and
whether the order came up. Per arm, over all orders:

  up_strong     the share that comes up where the weaker of the two halves is in the top quarter
  up_weak       the same where it is at or below the median
  weaker_up, weaker_silent   the median of the weaker half, of orders that come up and that don't
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import late
import longer
import numpy as np
from late import UP, order, two


def orders_of(raw: dict[str, Any]) -> dict[str, list[tuple[float, bool]]]:
    """Per arm: (weight of the weaker half, came up) of every taught order of one wiring."""
    own, _ = late.per_minute(raw, longer.ARMS)
    out: dict[str, list[tuple[float, bool]]] = {m: [] for m in longer.MODES}
    for i, (pair, mode) in enumerate(longer.ARMS):
        for o, names in enumerate(two.orders("separate", pair)):
            a, b, c = (two.NAMES.index(p) for p in names)
            weaker = np.minimum(raw["link"][i, :, a, b], raw["link"][i, :, b, c])
            out[mode] += [
                (float(w), bool(n >= UP)) for w, n in zip(weaker, own[i, :, o], strict=True)
            ]
    return out


def look(wirings: list[dict[str, list[tuple[float, bool]]]]) -> dict[str, Any]:
    out: dict[str, Any] = {"wirings_read": len(wirings)}
    for m in longer.MODES:
        weaker, up = np.array([x for w in wirings for x in w[m]]).T
        up = up > 0
        middle, high = np.quantile(weaker, [0.5, 0.75])
        found = {
            "up_strong": up[weaker > high].mean(),
            "up_weak": up[weaker <= middle].mean(),
            "weaker_up": np.median(weaker[up]),
            "weaker_silent": np.median(weaker[~up]),
        }
        out |= {f"{k}_{m}": round(float(v), 4) for k, v in found.items()}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="directory of the main run")
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/raw.npz"))
    wirings, read = [], []
    for d in dirs:
        if json.loads((d / "summary.json").read_text())["usable"]:
            with np.load(d / "raw.npz") as z:
                wirings.append(orders_of(dict(z)))
            read.append(f"{order.exp1.shown(d)}/raw.npz")
    summary = look(wirings)
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/spontaneous-recall/code/weak_half.py --out {shown(a.out)}"
    extra = {"theme": "spontaneous-recall", "command": f"{command} --root {shown(a.root)}"}
    order.record(a.out, summary, extra | {"seeds": [], "config": {"up": UP}, "raw": read})
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
