"""Small try 2: does memory 1 call up memory 2 when its end is only like the cue of memory 2?

    python research/memory-to-memory/code/alike.py --out DIR --topology 1300

Memory 1 is A -> M (and C -> N). Memory 2 starts from a place shifted by 0 to 4 receptors: m -> B
(and n -> D), so m shares 4, 3, 2, 1 or 0 of M's receptors. Taught in turns, as in experiment 1.
Then only A is poked. Each place is shifted to the side on which more room is left, and only
wirings with enough of it (``room``) are taken, or m would be partly another place.
Used wirings and their places come from shared-middle. Exploration, no lines.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import linking  # first: it puts the shared code on the path

# isort: split
import base
import numpy as np
import order
import two

USED = linking.ROOT / "research/shared-middle/results"
ROOM = 5
SHIFTS = (0, 1, 2, 3, 4)
READS = ("none", "start", "start_cut", "cue")
ALIKE = str.maketrans("MN", "mn")


def shifted(at: dict[str, int], by: int) -> dict[str, int]:
    """The places, and ``m`` and ``n``: M and N moved by ``by`` receptors, away from the others."""
    out, last = dict(at), two.WIDTH - two.SIZE
    for p in "MN":
        rest = [x for k, x in out.items() if k != p]
        far = [x for x in (-two.SIZE, two.SIZE) if 0 <= at[p] + x <= last]
        side = max(far, key=lambda x: min(abs(at[p] + x - y) for y in rest))
        out[p.lower()] = at[p] + by * side // two.SIZE
    return out


def room(at: dict[str, int]) -> int:
    """How near the furthest shift brings the nearest two places (the shifted one and its own
    place aside). Below 4 they share receptors, and poking one is poking the other."""
    full = shifted(at, two.SIZE)
    near = [abs(full[p] - x) for p in "mn" for k, x in full.items() if k not in (p, p.upper())]
    return min(near)


def lessons(pair: str, seed: int) -> list[str]:
    ways = ["".join(w) for w in base.orders("separate", pair)]
    second = {w[1:]: w[1:].translate(ALIKE) for w in ways}
    return [second.get(x, x) for x in linking.lessons("turns", pair, seed)]


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(way, read, end own/other, and the middle): share of branches in which it came on."""
    seed, by, pair, topology, owner, old, who = args
    at, ways = shifted(old, by), base.orders("separate", pair)
    taught = [base.stroke(x, at) for x in lessons(pair, seed)]
    learned, new = base.teach(seed, topology, taught)
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w in ways:
        start, cue = base.stroke(w[0], at), w[1].lower()
        cut = f.without(np.union1d(base.zone(at[w[1]]), base.zone(at[cue])))
        todo += [(None, None), (start, None), (start, cut), (base.stroke(cue, at), None)]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((2, len(READS), 3))
    for row in f.read(todo):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = base.onsets(t, u, groups, base.RUN_MS)[:, slice(*linking.WINDOW)].any(1)
            out[i, r] += [on[who[x]] for x in (ways[i][2], ways[1 - i][2], ways[i][1])]
    return out / order.BRANCHES


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[9860, 9864])
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    d = next(USED.glob(f"exp*/topology{a.topology}"))
    old = json.loads((d / "summary.json").read_text())
    if not old["usable"] or room(old["at"]) < ROOM:
        raise SystemExit("this wiring was not usable, or its places are too close")
    with np.load(d / "raw.npz") as z:
        owner = z["owner"]
    seeds = list(range(*a.seeds))
    todo = [
        (s, by, pair, a.topology, owner, old["at"], old["place_assembly"])
        for by in SHIFTS
        for pair in two.PAIRS
        for s in seeds
    ]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(SHIFTS), len(two.PAIRS), len(seeds), 2, len(READS), 3)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", share=got, shifts=SHIFTS, seeds=seeds)
    m = got.mean((1, 2, 3))
    summary: dict[str, Any] = {"topology": a.topology, "usable": True}
    summary["at"] = {by: shifted(old["at"], by) for by in SHIFTS}
    for i, by in enumerate(SHIFTS):
        for j, read in enumerate(READS):
            own, other, mid = (round(float(x), 4) for x in m[i, j])
            summary[f"shift{by}_{read}"] = {"own": own, "other": other, "middle": mid}
    shown = order.exp1.shown
    command = f"python research/memory-to-memory/code/alike.py --out {shown(a.out)}"
    extra = {
        "theme": "memory-to-memory",
        "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": linking.WINDOW, "gap_ms": base.GAP, "width": two.WIDTH},
    }
    order.record(a.out, summary, extra)
    lead = [summary[f"shift{by}_start"] for by in SHIFTS]
    print(a.topology, [round(100 * (x["own"] - x["other"]), 1) for x in lead])


if __name__ == "__main__":
    main()
