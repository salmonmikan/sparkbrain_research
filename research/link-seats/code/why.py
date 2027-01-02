#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""A small try, not evidence: what makes the first order weaker when a new order that shares one
place with it is taught? Links that got weaker, or links that got stronger beside them?

    python research/link-seats/code/why.py --run --wirings 48 --cache DIR
    python research/link-seats/code/why.py          # the table, from results/exp9/why.npz

Lives are those of slower.py, on its wirings (used by then), cut after the round that teaches the
first new order. The field is looked at once more with two made-up sets of links: every link that
the new order weakened put back (``back``), and every link that it strengthened or that was born
meanwhile taken back to what it was (``apart``). Both together are the field before.
"""

from __future__ import annotations

import argparse
import ctypes as ct
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import hour
import amount
import numpy as np

import full
import returns
from full import PHYSICS, lead

HERE = Path(__file__).resolve().parents[1] / "results"
KEPT, FROM, SEED = HERE / "exp9/why.npz", HERE / "exp8/main/raw.npz", 6100
ARMS = {"plain": 1.0, "slow": 0.25}  # a unit's clock moves on by so many times 30 s
SETS = ("before", "after", "back", "apart", "again")
SUMS = ("before", "after", "grown", "faded", "pushed")


def links(live: Any, topology: int) -> tuple[dict[Any, float], dict[Any, float], np.ndarray]:
    """Weight of every link, delay of those that were born, and grown, faded, pushed aside."""
    old, new = full.keep.learned(live, topology, PHYSICS)
    born = {(int(s), int(t)): float(w) for s, t, w, _ in new}
    delay = {(int(s), int(t)): float(d) for s, t, _, d in new}
    rows = np.zeros((3, live.m))
    live.lib.sim_ledger(live.ptr, *(r.ctypes.data_as(ct.c_void_p) for r in rows))
    return old | born, delay, rows[:, live.pick]


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, topology, at, own, taught, times = args
    how = (returns.HOW[0], (returns.FIELD[0] * times, *returns.FIELD[1:]))
    seen: list[Any] = []
    look, learned = full.look, full.keep.learned

    def noting(s: int, t: int, a: Any, o: Any, live: Any) -> np.ndarray:
        seen.append((*links(live, t), sorted(learned(live, t, PHYSICS)[0]), live.new.copy()))
        return look(s, t, a, o, live)

    full.look = noting
    try:
        looks = hour.rounds(seed, topology, at, own, taught, *how)[0]
    finally:
        full.look = look
    (was, d0, l0, keys, pairs), (now, d1, l1, *_) = seen[2], seen[3]
    delay, every = d0 | d1, sorted(was.keys() | now.keys())
    out = [looks[1, 0], looks[1, 1]]
    try:
        for choose in (max, min, lambda _, x: x):  # the last is the field after, as a check
            w = {k: choose(was.get(k, 0.0), now.get(k, 0.0)) for k in every}
            born = np.array([(*k, w[k], delay[k]) for k in every if k in delay and w[k] > 0])
            full.keep.learned = lambda *_, w=w, b=born: ({k: w[k] for k in keys}, b)
            out.append(look(seed, topology, at, own, None))
    finally:
        full.keep.learned = learned
    # the links that carry the first order, step by step
    change = (l1 - l0)[[0, 1, 2]]
    index = {k: i for i, k in enumerate([*keys, *map(tuple, pairs.tolist())])}
    sums = np.zeros((2, len(SUMS)))
    for step in range(2):
        a, b = (set(own[taught[0][step + i]].tolist()) for i in range(2))
        for k in every:
            if k[0] in a and k[1] in b:
                row = (was.get(k, 0.0), now.get(k, 0.0), *change[:, index[k]])
                sums[step] += row
    return np.array(out), sums


def run(wirings: int, cache: Path, jobs: int) -> dict[str, np.ndarray]:
    with np.load(FROM) as z:
        wiring, at, orders = z["wiring"][:wirings], z["at"][:wirings], z["orders"][:wirings]
    with Pool(jobs) as pool:
        found = full.find(pool, range(wiring[0], wiring[-1] + 1), jobs, wirings)
        if list(found) != wiring.tolist() or any(
            (found[t][0] != a).any() for t, a in zip(wiring, at, strict=True)
        ):
            raise RuntimeError("these are not the wirings of experiment 8")
        todo = [
            (SEED, int(t), *found[t], [tuple(map(int, x)) for x in o[:2]], ARMS[a])
            for a in ARMS for t, o in zip(wiring, orders, strict=True)
        ]  # fmt: skip
        got = pool.map(life, todo, chunksize=1)
    shape = (len(ARMS), wirings)
    return {
        "looks": np.array([g[0] for g in got]).reshape(*shape, len(SETS), full.PLACES, full.PLACES),
        "sums": np.array([g[1] for g in got]).reshape(*shape, 2, len(SUMS)),
        "orders": orders[:, :2],
        "wiring": wiring,
    }


def table(raw: dict[str, np.ndarray]) -> str:
    def said(x: np.ndarray, by: float = 100) -> str:
        return "{:6.1f} [{:5.1f}, {:5.1f}]".format(*(by * v for v in amount.interval(x, 0.95)))

    lines = []
    for a, name in enumerate(ARMS):
        f = np.array([
            [lead(m, o[0]) for m in sets]
            for sets, o in zip(raw["looks"][a], raw["orders"], strict=True)
        ])  # fmt: skip
        lines += [f"{name}: lead of the first order"]
        lines += [f"  {s:8}{said(f[:, i])}" for i, s in enumerate(SETS)]
        off = 100 * np.abs(f[:, 4] - f[:, 1]).max()
        lines += [
            f"  'again' differs from 'after' by at most {off:.1f}",
            f"  lost      {said(f[:, 1] - f[:, 0])}",
            f"  won back when what weakened is put back     {said(f[:, 2] - f[:, 1])}",
            f"  won back when what grew is taken away       {said(f[:, 3] - f[:, 1])}",
            "  its links, sum of weights per step: " + ", ".join(SUMS),
        ]
        for step in range(2):
            lines.append("  " + "".join(f"{x:9.2f}" for x in raw["sums"][a][:, step].mean(0)))
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--wirings", type=int, default=48)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--out", type=Path, default=KEPT)
    a = p.parse_args()
    if a.run:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(a.out, **run(a.wirings, a.out.parent, a.jobs))
    with np.load(a.out) as z:
        print(table(dict(z)))


if __name__ == "__main__":
    main()
