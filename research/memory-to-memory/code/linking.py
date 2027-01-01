"""Small try 1: does one memory call up the next, when the two were never seen together?

    python research/memory-to-memory/code/linking.py --out DIR --topology 1300

Memory 1 is A -> M (and C -> N), memory 2 is M -> B (and N -> D), each taught by pokes 40 ms apart.
Nobody ever shows A and then B. Then only A is poked. If memory 1 calls up memory 2, B comes on more
than D. The ends are taught both ways round, so where the places lie cancels out.

Arms:
  whole     A -> M -> B in one go (what the theme shared-middle taught)
  pieces    all of memory 1, then all of memory 2
  swapped   all of memory 2, then all of memory 1
  backward  memory 1, then B -> M and D -> N: the same pokes as often, the second one turned round
  first     memory 1 only
  mixed     both memories, the four pairs in an order drawn by lot
  turns     a quarter of memory 1, a quarter of memory 2, and so on
  turns_back  turns, but memory 2 turned round: the comparison for turns
  longer    pieces, with memory 2 shown twice as often
  crossed   mixed, but memory 2 turned round: the comparison for mixed
Used wirings and their places come from shared-middle, experiment 1. Exploration, no lines.
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/shared-middle/code"))

import base  # noqa: E402

# isort: split
import numpy as np  # noqa: E402
import order  # noqa: E402
import two  # noqa: E402

ARMS = ("whole", "pieces", "swapped", "backward", "first")
LATER = ("mixed", "turns", "longer", "crossed")
READS = ("none", "start", "start_cut", "mid")
WINDOW = (10, 80)
USED = ROOT / "research/shared-middle/results/exp1"


def lessons(arm: str, pair: str, seed: int) -> list[str]:
    """What is poked, in turn. ``AM``: A, and M 40 ms later."""
    ways = base.orders("separate", pair)
    one, two_ = [w[0] + w[1] for w in ways], [w[1] + w[2] for w in ways]
    if arm in ("mixed", "crossed"):
        four = one + (two_ if arm == "mixed" else [x[::-1] for x in two_])
        return [four[i] for i in base.turns(seed, kinds=4)]
    if arm in ("turns", "turns_back"):
        two_ = two_ if arm == "turns" else [x[::-1] for x in two_]
        n = two.CYCLES // 4
        blocks = [(x, base.turns(seed + 1000 * k, cycles=n)) for k, x in enumerate([one, two_] * 4)]
        return [x[i] for x, turn in blocks for i in turn]
    parts = {
        "longer": [one, two_, two_],
        "whole": [["".join(w) for w in ways]],
        "first": [[w[0] + w[1] for w in ways]],
        "pieces": [[w[0] + w[1] for w in ways], [w[1] + w[2] for w in ways]],
        "swapped": [[w[1] + w[2] for w in ways], [w[0] + w[1] for w in ways]],
        "backward": [[w[0] + w[1] for w in ways], [w[2] + w[1] for w in ways]],
    }[arm]
    turns = [base.turns(seed + 1000 * k) for k in range(len(parts))]
    return [both[i] for both, turn in zip(parts, turns, strict=True) for i in turn]


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(way, read, end own/other, and the middle): share of branches in which it came on."""
    seed, arm, pair, topology, owner, at, who = args
    ways = base.orders("separate", pair)
    taught = [base.stroke(x, at) for x in lessons(arm, pair, seed)]
    learned, new = base.teach(seed, topology, taught)
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w in ways:
        cut = f.without(base.zone(at[w[1]]))
        todo += [(None, None), (base.stroke(w[0], at), None)]
        todo += [(base.stroke(w[0], at), cut), (base.stroke(w[1], at), None)]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((2, len(READS), 3))
    for row in f.read(todo):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = base.onsets(t, u, groups, base.RUN_MS)[:, slice(*WINDOW)].any(1)
            w, other = ways[i], ways[1 - i]
            out[i, r] += [on[who[w[2]]], on[who[other[2]]], on[who[w[1]]]]
    return out / order.BRANCHES


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[9860, 9864])
    p.add_argument("--arms", nargs="+", default=list(ARMS))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    d = USED / f"topology{a.topology}"
    old = json.loads((d / "summary.json").read_text())
    if not old["usable"]:
        raise SystemExit("this wiring was not usable")
    with np.load(d / "raw.npz") as z:
        owner = z["owner"]
    seeds = list(range(*a.seeds))
    todo = [
        (s, arm, pair, a.topology, owner, old["at"], old["place_assembly"])
        for arm in a.arms
        for pair in two.PAIRS
        for s in seeds
    ]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(a.arms), len(two.PAIRS), len(seeds), 2, len(READS), 3)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", share=got, arms=a.arms, seeds=seeds)
    m = got.mean((1, 2, 3))
    summary: dict[str, Any] = {"topology": a.topology, "usable": True}
    for i, arm in enumerate(a.arms):
        for j, read in enumerate(READS):
            own, other, mid = (round(float(x), 4) for x in m[i, j])
            summary[f"{arm}_{read}"] = {"own": own, "other": other, "middle": mid}
    base.order.record(
        a.out,
        summary,
        {
            "theme": "memory-to-memory",
            "command": "python research/memory-to-memory/code/linking.py "
            f"--out {order.exp1.shown(a.out)} --topology {a.topology} "
            f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(a.arms)}",
            "raw": [f"{order.exp1.shown(a.out)}/raw.npz"],
            "seeds": seeds,
            "config": {"window_ms": WINDOW, "gap_ms": base.GAP, "width": two.WIDTH},
        },
    )
    for arm in a.arms:
        x = summary[f"{arm}_start"]
        print(arm, x, round(100 * (x["own"] - x["other"]), 1))


if __name__ == "__main__":
    main()
