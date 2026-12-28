"""Experiment 2, afterwards: is the taught order in the connections, and what does a poke do
to the other Assemblies? Exploratory: written after the result of order.py was known.

    python research/assembly-chain/code/order_trace.py --out DIR

1. order in the connections: teach LR and RL again (same seeds, so the same weights) and
   guess the arm of each life from its weights alone, by the nearer mean of the other lives.
2. weights of connections pointing right or left after LR, minus after RL.
3. from the saved onsets: how many onsets of the Assemblies other than the poked place's
   come 20-200 ms after a poke, next to no poke.
4. from the saved onsets: after a poke on the middle, how often the taught and the untaught
   side's Assembly comes on, next to no poke.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import order

WIRINGS = range(51, 59)
SEEDS = range(1000, 1048)
FROM = order.ROOT / "research/assembly-chain/results/exp2"


def _weights(args: tuple[int, str, int]) -> np.ndarray:
    return np.array(list(order.teach(*args).values()))


def guess(a: np.ndarray, b: np.ndarray) -> float:
    """Share of lives whose arm is right: nearer to the other lives' mean of its own arm."""
    n, right = len(a), 0.0
    for i in range(n):
        rest = np.arange(n) != i
        ma, mb = a[rest].mean(0), b[rest].mean(0)
        for v, own, other in ((a[i], ma, mb), (b[i], mb, ma)):
            right += ((v - own) ** 2).sum() < ((v - other) ** 2).sum()
    return right / (2 * n)


def in_connections(pool: Any, topology: int) -> dict[str, float]:
    ref = order.Field(order.FieldPhysics(), 0, 1, topology)
    rows = zip(ref.src, ref.dst, ref.w, strict=True)
    start = {(int(s), int(t)): w for s, t, w in rows if w > 0}
    keys = sorted(start)
    w0 = np.array([start[k] for k in keys])
    lives = {
        arm: np.array(pool.map(_weights, [(s, arm, topology) for s in SEEDS], chunksize=4)) / w0
        for arm in ("LR", "RL")
    }
    dx = np.array([t % 16 - s % 16 for s, t in keys])
    gap = lives["LR"].mean(0) - lives["RL"].mean(0)
    return {
        "guess": guess(lives["LR"], lives["RL"]),
        "rightward": float(gap[dx > 0].mean()),
        "leftward": float(gap[dx < 0].mean()),
    }


def in_response(topology: int) -> dict[str, float]:
    with np.load(FROM / f"topology{topology}/raw.npz") as z:
        on = order.came_on(dict(z))
    window = on[..., order.FIRST_MS : order.LAST_MS]
    place = {p: j for p, (j, _) in order.place_assemblies(on[0]).items()}
    arms, out = list(order.ARMS), {}
    for name, ways in (("before", ("before",) * 2), ("taught", ("LR", "RL"))):
        extra, base = [], []
        for arm, p in zip(ways, "LR", strict=True):
            rest = np.arange(on.shape[4]) != place[p]
            x = window[arms.index(arm)][..., rest, :].sum((-1, -2)).mean((0, 2))
            extra.append(x[order.POKES.index(p)] / x[0] - 1)
            base.append(x[0])
        out[f"others_{name}"] = float(np.mean(extra))
        out[f"others_none_{name}"] = float(np.mean(base))
    mid = {}
    for arm in ("MR", "ML"):
        for side in "LR":
            x = window[arms.index(arm)][:, :, :, place[side]].any(-1).mean((0, 2))
            mid[arm, side] = float(x[order.POKES.index("M")] - x[0])
    out["mid_taught_side"] = (mid["MR", "R"] + mid["ML", "L"]) / 2
    out["mid_other_side"] = (mid["MR", "L"] + mid["ML", "R"]) / 2
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:
        rows = {t: in_connections(pool, t) | in_response(t) for t in WIRINGS}
    summary: dict[str, Any] = {
        k: round(float(np.mean([r[k] for r in rows.values()])), 4) for k in rows[WIRINGS[0]]
    }
    summary["guess_lowest"] = round(min(r["guess"] for r in rows.values()), 4)
    summary["fewer_others_taught"] = sum(r["others_taught"] < 0 for r in rows.values())
    summary["per_wiring"] = {
        str(t): {k: round(v, 4) for k, v in r.items()} for t, r in rows.items()
    }
    extra = {
        "command": f"python research/assembly-chain/code/order_trace.py --out "
        f"{order.exp1.shown(a.out)}",
        "seeds": list(SEEDS),
        "config": {"wirings": list(WIRINGS), "exploratory": True},
        "raw": [f"research/assembly-chain/results/exp2/topology{t}/raw.npz" for t in WIRINGS],
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
