"""Small try 3: three memories taught apart. Does the first reach the end of the third?

    python research/memory-to-memory/code/chain.py --out DIR --topology 16101

Memory 1 is A -> M, memory 2 M -> B, memory 3 B -> E (the other way: C -> N, N -> D, D -> F; the
last ends E and F are taught both ways round). Then only A is poked.

  turns  a quarter of memory 1, of memory 2, of memory 3, and so on
  back   the same, with memory 3 turned round (E -> B)
  whole  A -> M -> B -> E in one go, for reference

Used wirings; their screen comes from experiment 1 and shared-middle. Exploration, no lines.
"""

from __future__ import annotations

import argparse
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import linking  # first: it puts the shared code on the path

# isort: split
import base
import numpy as np
import order
import two

USED = ("research/memory-to-memory/results/exp1", "research/shared-middle/results")
NAMES = ("A", "M", "B", "E", "C", "N", "D", "F")
STEPS = ("AM", "MB", "BE", "BF", "CN", "ND", "DF", "DE")
ARMS, PAIRS = ("turns", "back", "whole"), ("X", "Y")
READS = ("none", "start", "cut_first", "cut_second", "second", "third")
WINDOW = (10, 120)
DRAWS, TRIED = 400_000, 4_000
AFTER = 40  # turns of half a second


def choose(share: np.ndarray, topology: int) -> dict[str, int]:
    """As ``two.choose``, for eight places. Empty if they are not clear enough."""
    over, n = share[1:] - share[0], len(NAMES)
    rng, gaps = np.random.default_rng(topology), two.APART * np.arange(n)
    at = np.sort(rng.integers(0, len(over) - gaps[-1], (DRAWS, n)), 1) + gaps
    at = rng.permuted(at, axis=1)
    col = {k: at[:, i] for i, k in enumerate(NAMES)}
    at = np.unique(at[np.all([abs(col[a] - col[b]) <= two.FAR for a, b in STEPS], 0)], axis=0)
    best, out = order.CLEAR, {}
    for x in rng.permutation(at)[:TRIED]:
        who, c = two.clear(over[x])
        if len(set(who)) == n and c.min() >= best:
            best, out = float(c.min()), dict(zip(NAMES, x.tolist(), strict=True))
    return out


def ways(pair: str) -> tuple[str, str]:
    return ("AMBE", "CNDF") if pair == "X" else ("AMBF", "CNDE")


def lessons(arm: str, pair: str, seed: int) -> list[str]:
    """``turns*4``: four times as many rounds (small try 5 only). ``turns+recall``, ``turns+rest``:
    AFTER more turns with only the starts poked, or nothing (small try 6 only)."""
    arm, _, after = arm.partition("+")
    both = ways(pair)
    if after:
        more = {"recall": [w[0] for w in both], "rest": ["-", "-"]}[after]
        turns = base.turns(seed + 9000, cycles=AFTER // 2)
        return lessons(arm, pair, seed) + [more[i] for i in turns]
    arm, _, times = arm.partition("*")
    if arm == "whole":
        return [both[i] for i in base.turns(seed)]
    parts = [[w[i : i + 2] for w in both] for i in range(3)]
    turned = {"back": 2, "gap": 1}.get(arm)  # gap: experiment 3 only
    if turned:
        parts[turned] = [x[::-1] for x in parts[turned]]
    n = two.CYCLES // 4
    return [
        part[i]
        for k, part in enumerate(parts * (4 * int(times or 1)))
        for i in base.turns(seed + 1000 * k, cycles=n)
    ]


def came_on(t: np.ndarray, u: np.ndarray, groups: list[np.ndarray]) -> np.ndarray:
    """(Assembly, ms in the window) onsets. The raster must hold the whole run: it puts any later
    spike in its last ms, which would then count as an onset."""
    return base.onsets(t, u, groups, base.RUN_MS)[:, slice(*WINDOW)]


def life(args: tuple[Any, ...]) -> np.ndarray:
    """(way, read, what): share of branches in which it came on: own last end, other last end,
    first middle, own second middle."""
    seed, arm, pair, topology, owner, at, who = args
    both = ways(pair)
    learned, new = base.teach(
        seed, topology, [base.stroke(x, at) for x in lessons(arm, pair, seed)]
    )
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w in both:
        start = base.stroke(w[0], at)
        todo += [(None, None), (start, None)]
        todo += [(start, f.without(base.zone(at[p]))) for p in w[1:3]]
        todo += [(base.stroke(p, at), None) for p in w[1:3]]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.zeros((2, len(READS), 4))
    for row in f.read(todo):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = came_on(t, u, groups).any(1)
            w, x = both[i], both[1 - i]
            out[i, r] += [on[who[p]] for p in (w[3], x[3], w[1], w[2])]
    return out / order.BRANCHES


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[9870, 9874])
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    d = next(x for u in USED for x in (linking.ROOT / u).glob(f"**/topology{a.topology}"))
    with np.load(d / "raw.npz") as z:
        owner, screen = z["owner"], z["screen"]
    at = choose(screen, a.topology)
    if not at:
        raise SystemExit(f"{a.topology}: no eight places are clear enough")
    who, c = two.clear((screen[1:] - screen[0])[list(at.values())])
    named = dict(zip(NAMES, who.tolist(), strict=True))
    seeds = list(range(*a.seeds))
    todo = [(s, arm, x, a.topology, owner, at, named) for arm in ARMS for x in PAIRS for s in seeds]
    with Pool(a.jobs) as pool:
        got = np.array(pool.map(life, todo, chunksize=1))
    got = got.reshape(len(ARMS), len(PAIRS), len(seeds), 2, len(READS), 4)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", share=got, seeds=seeds)
    summary: dict[str, Any] = {"topology": a.topology, "usable": True, "at": at}
    summary["clear"] = round(float(c.min()), 4)
    for arm, x in zip(ARMS, got.mean((1, 2, 3)), strict=True):
        for read, y in zip(READS, x, strict=True):
            own, other, first, second = (round(float(v), 4) for v in y)
            summary[f"{arm}_{read}"] = {"own": own, "other": other} | {"M": first, "B": second}
    shown = order.exp1.shown
    command = f"python research/memory-to-memory/code/chain.py --out {shown(a.out)}"
    extra = {
        "theme": "memory-to-memory",
        "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"window_ms": WINDOW, "gap_ms": base.GAP, "width": two.WIDTH},
    }
    order.record(a.out, summary, extra)
    lead = {k: round(100 * (v["own"] - v["other"]), 1) for k, v in summary.items() if "start" in k}
    print(a.topology, lead)


if __name__ == "__main__":
    main()
