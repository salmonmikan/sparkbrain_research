"""Small try 7: where does the chain of three memories get lost?

    python research/memory-to-memory/code/where.py --out DIR --from EXP3_TOPOLOGY_DIR

The wirings, places, seeds and teaching of experiment 3. Only the start A is poked. What came on is
kept for every single time, so the lead at the last end can be counted apart: did the first middle
M come on, and after it the right second middle B, the other way's D, both of them or neither?
Used wirings, exploration, no lines.

    python research/memory-to-memory/code/where.py --out DIR --across    # the table
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import chain  # first: it puts the shared code on the path

# isort: split
import base
import numpy as np
import order
import three
from chain_across import told

POKES = ("start", "second", "third")  # A, the first middle, the second middle
WHAT = ("own", "other", "M", "B", "D")


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(way, poke, branch, what): did it come on."""
    seed, pair, topology, owner, at, who = args
    both = chain.ways(pair)
    learned, new = base.teach(
        seed, topology, [base.stroke(x, at) for x in chain.lessons("turns", pair, seed)]
    )
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((2, len(POKES), order.BRANCHES, len(WHAT)), bool)
    for b, row in enumerate(f.read([(base.stroke(p, at), None) for w in both for p in w[:3]])):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(POKES))
            on = chain.came_on(t, u, groups).any(1)
            w, x = both[i], both[1 - i]
            out[i, r, b] = [on[who[p]] for p in (w[3], x[3], w[1], w[2], x[2])]
    return out


def cases(got: np.ndarray) -> dict[str, np.ndarray]:
    """Which times, from (..., what)."""
    m, b, d = got[..., 2], got[..., 3], got[..., 4]
    return {
        "all": m | ~m,
        "M": m,
        "M_right": m & b & ~d,
        "M_wrong": m & ~b & d,
        "M_both": m & b & d,
        "M_neither": m & ~b & ~d,
        "no_M": ~m,
    }


def parted(got: np.ndarray) -> dict[str, list[float | None]]:
    """Per case of the start poke: its share of the times, and own and other end in it (None if
    it never happened)."""
    x, out = got[..., POKES.index("start"), :, :], {}
    for k, c in cases(x).items():
        out[k] = [
            float(c.mean()),
            *(float(x[..., j][c].mean()) if c.any() else None for j in (0, 1)),
        ]
    return out


def table(out: Path) -> None:
    rows = []
    for d in sorted(out.glob("topology*")):
        with np.load(d / "raw.npz") as z:
            rows.append(parted(z["on"]))
    print("| case | share of times | own | other | lead ± 2 s.e., wirings above 0 | share x lead |")
    for k in rows[0]:
        x = 100 * np.array([r[k] for r in rows], float)
        part = np.nan_to_num(x[:, 0] * (x[:, 1] - x[:, 2]) / 100)  # adds up to the whole lead
        share, x = x[:, 0].mean(), x[~np.isnan(x).any(1)]
        print(f"| {k} | {share:.1f} | {x[:, 1].mean():.1f} | {x[:, 2].mean():.1f} |", end="")
        print(f" {told(x[:, 1] - x[:, 2])} | {told(part)} |")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--from", type=Path, dest="source")
    p.add_argument("--across", action="store_true")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.across:
        return table(a.out)
    old = json.loads((a.source / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit(f"{a.source}: not usable")
    with np.load(a.source / "raw.npz") as z:
        owner = z["owner"]
    at, who, seeds = old["at"], old["place_assembly"], list(range(*three.SEEDS))
    todo = [(s, x, old["topology"], owner, at, who) for x in chain.PAIRS for s in seeds]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(chain.PAIRS), len(seeds), *got.shape[1:])
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", on=got, seeds=seeds)
    summary: dict[str, Any] = {"topology": old["topology"], "at": at}
    for r, k in enumerate(POKES):
        x = got[:, :, :, r].mean((0, 1, 2, 3))
        summary[k] = dict(zip(WHAT, x.round(4).tolist(), strict=True))
    summary["parted"] = {
        k: [None if y is None else round(y, 4) for y in v] for k, v in parted(got).items()
    }
    shown = order.exp1.shown
    extra = {
        "theme": "memory-to-memory",
        "command": "python research/memory-to-memory/code/where.py"
        f" --out {shown(a.out)} --from {shown(a.source)}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": chain.WINDOW, "gap_ms": base.GAP},
    }
    order.record(a.out, summary, extra)
    print(old["topology"], summary["start"], summary["parted"])


if __name__ == "__main__":
    main()
