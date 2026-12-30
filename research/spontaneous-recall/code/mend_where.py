"""Is it the place, or the life, that keeps an order from coming up? Looked at after the main run.

    python research/spontaneous-recall/code/mend_where.py --out DIR --root .../exp4/main

Reads the raw.npz of mend.py; no field runs again. Which of the four taught orders of a wiring
came up in the 60 s before anything was added, life by life. Pairs of (order, life) are compared
within a wiring; "again" is how often the second came up when the first did, over all wirings:

  same_order   the same order in another life: same places, other noise and other teaching
  same_middle  another life, the order with the same start and middle and the other end
  same_end     another life, the order with the same end and the other start and middle
  other        another life, no place in common
  same_life    the other order of the same field

always / never: of the orders of a wiring, the share that comes up in 7-8 of 8 lives, in 0-1 of 8.
by_chance_*: the same if every order of a wiring came up equally often.
*_over_other: the difference from "other", with 95% of 10,000 draws of the wirings.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import mend
import numpy as np
from mend import UP, order, two

ORDERS = [(p, j) for p in range(2) for j in range(2)]
KINDS = ("same_order", "same_middle", "same_end", "other")


def came_up(raw: dict[str, Any]) -> np.ndarray:
    """(order, life): did it come up before anything was added."""
    own, _ = mend.per_minute(raw)
    x = np.stack([own[mend.ARMS.index((p, "rest")), 0] for p in two.PAIRS]) >= UP
    return np.stack([x[p, :, j] for p, j in ORDERS])


def kind(a: int, b: int) -> str:
    one, two_ = (two.orders("separate", two.PAIRS[p])[j] for p, j in (ORDERS[a], ORDERS[b]))
    if a == b:
        return "same_order"
    if one[1] == two_[1]:
        return "same_middle"
    return "same_end" if one[2] == two_[2] else "other"


def counts(up: np.ndarray) -> dict[str, np.ndarray]:
    """Per kind of pair: how often the first came up, and how often both did."""
    k, n = up.shape
    out = {name: np.zeros(2) for name in (*KINDS, "same_life")}
    apart = ~np.eye(n, dtype=bool)
    for a in range(k):
        for b in range(k):
            both = np.outer(up[a], up[b])
            out[kind(a, b)] += [up[a].sum() * (n - 1), both[apart].sum()]
            if a != b and ORDERS[a][0] == ORDERS[b][0]:
                out["same_life"] += [up[a].sum(), (up[a] & up[b]).sum()]
    return out


def extremes(up: np.ndarray) -> list[float]:
    share = up.sum(1)
    return [float((share >= up.shape[1] - 1).mean()), float((share <= 1).mean())]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True)
    a = p.parse_args()
    rng = np.random.default_rng(0)
    rows: list[dict[str, np.ndarray]] = []
    seen, drawn, used = [], [], []
    for d in sorted(a.root.glob("topology*/raw.npz")):
        with np.load(d) as z:
            if "free" not in z:
                continue
            up = came_up(dict(z))
        used.append(str(d))
        rows.append(counts(up))
        seen.append(extremes(up))
        mixed = [rng.permutation(up.ravel()).reshape(up.shape) for _ in range(200)]
        drawn.append(np.mean([extremes(x) for x in mixed], 0))
    summary: dict[str, Any] = {"wirings": len(used)}
    pick = rng.integers(len(rows), size=(10_000, len(rows)))
    again, draws = {}, {}
    for name in rows[0]:
        x = np.array([r[name] for r in rows])
        first, both = x.sum(0)
        again[name] = both / first
        draws[name] = x[pick, 1].sum(1) / x[pick, 0].sum(1)
        summary[f"again_{name}"] = round(float(again[name]), 4)
    for name in [k for k in again if k != "other"]:
        ends = np.quantile(draws[name] - draws["other"], [0.025, 0.975])
        found = [again[name] - again["other"], *ends]
        summary[f"{name}_over_other"] = [round(float(v), 4) for v in found]
    for name, x in (("", seen), ("by_chance_", drawn)):
        always, never = np.mean(x, 0)
        summary |= {f"{name}always": round(float(always), 4)}
        summary |= {f"{name}never": round(float(never), 4)}
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = "python research/spontaneous-recall/code/mend_where.py"
    command += f" --out {shown(a.out)} --root {shown(a.root)}"
    extra = {"theme": "spontaneous-recall", "command": command, "seeds": list(range(*mend.SEEDS))}
    raw = [shown(Path(x)) for x in used]
    order.record(a.out, summary, extra | {"config": {"up": UP}, "raw": raw})
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
