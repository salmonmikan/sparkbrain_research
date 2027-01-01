"""Small try 4: do memories that share nothing call each other up?

    python research/memory-to-memory/code/unlinked.py --out DIR --from EXP3_TOPOLOGY_DIR

The wirings, places and seeds of experiment 3, but memory 2 (M -> B) is left out: only A -> M and
B -> E are taught (C -> N and D -> F the other way; the ends E and F both ways round). M and B are
5 to 20 receptors apart. Then only A is poked. E should come on no more than F, unless being near
is enough. Used wirings, exploration, no lines.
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

READS = ("none", "start", "third")


def lessons(pair: str, seed: int) -> list[str]:
    left_out = {"".join(w[1:3]) for w in chain.ways(pair)}
    return [x for x in chain.lessons("turns", pair, seed) if x not in left_out]


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(way, read, what): share of branches in which own last end, the other last end, the first
    and the second middle came on."""
    seed, pair, topology, owner, at, who = args
    ways = chain.ways(pair)
    learned, new = base.teach(seed, topology, [base.stroke(x, at) for x in lessons(pair, seed)])
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w in ways:
        todo += [(None, None), (base.stroke(w[0], at), None), (base.stroke(w[2], at), None)]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((2, len(READS), 4))
    for row in f.read(todo):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = chain.came_on(t, u, groups).any(1)
            w, x = ways[i], ways[1 - i]
            out[i, r] += [on[who[p]] for p in (w[3], x[3], w[1], w[2])]
    return out / order.BRANCHES


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--from", type=Path, required=True, dest="source")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    old = json.loads((a.source / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit(f"{a.source}: not usable")
    with np.load(a.source / "raw.npz") as z:
        owner = z["owner"]
    at, who, seeds = old["at"], old["place_assembly"], list(range(*three.SEEDS))
    todo = [(s, x, old["topology"], owner, at, who) for x in chain.PAIRS for s in seeds]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(chain.PAIRS), len(seeds), 2, len(READS), 4)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", share=got, seeds=seeds)
    summary: dict[str, Any] = {"topology": old["topology"], "at": at}
    summary["apart"] = [abs(at[x] - at[y]) for x, y in ("MB", "ND")]
    for read, x in zip(READS, got.mean((0, 1)).transpose(1, 0, 2), strict=True):
        four = zip(("own", "other", "M", "B"), x.T, strict=True)
        summary[read] = {k: [round(float(v), 4) for v in y] for k, y in four}  # one per way
    shown = order.exp1.shown
    extra = {
        "theme": "memory-to-memory",
        "command": "python research/memory-to-memory/code/unlinked.py"
        f" --out {shown(a.out)} --from {shown(a.source)}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": chain.WINDOW, "gap_ms": base.GAP},
    }
    order.record(a.out, summary, extra)
    lead = np.subtract(summary["start"]["own"], summary["start"]["other"])
    print(old["topology"], summary["apart"], (100 * lead).round(1).tolist())


if __name__ == "__main__":
    main()
