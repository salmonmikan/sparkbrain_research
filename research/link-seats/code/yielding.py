#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""A small try, not evidence: who makes room when a link is strengthened?

A unit's inputs have a fixed total. When one is strengthened the others are pushed down, each in
proportion to its weight, so a link that carries an earlier order gives as much as one that never
carried anything. Here the links that carry nothing give first: those that were there from the
start and are not above NEAR times the weight they were born with. Only what they cannot give is
taken from all, as before.

    python research/link-seats/code/yielding.py --run --rounds 2 --wirings 48   # minutes
    python research/link-seats/code/yielding.py --run                           # the hour
    python research/link-seats/code/yielding.py                                 # the table

A second try (``--near 0 --wide 1.5``): the fixed total itself is larger, by that factor, so a
link can be strengthened without pushing others down until the unit is full again.

    python research/link-seats/code/yielding.py --run --near 0 --wide 1.5 --out FILE

A third (``--taught`` with those): the total starts as it is today and is raised, up to that factor,
only by what teaching adds, so what the field does by itself at rest finds no more room than now.
With ``--step 3`` one taught firing strengthens a link three times as much as it does today; with
``--most 6`` teaching can bring a link to six times its first weight, not three.

On the first wirings of experiment 8, used by then; its own lives are the comparison.
"""

from __future__ import annotations

import argparse
import ctypes as ct
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import hour
import full
import amount
import numpy as np
import returns
import seats
import split
import wider

HERE = Path(__file__).resolve().parents[1] / "results"
FROM, SEED, NEAR = HERE / "exp8/main/raw.npz", 6100, 1.1
OVER = "    double over = tot - s->budget[u];\n"
RAISE = """    if (s->top && busy && tot > s->budget[u])
        s->budget[u] = tot < s->top[u] ? tot : s->top[u];
"""
FIRST = """    if (s->near > 0 && over > 1e-12) {
        double room = 0, take;
        for (int j = a; j < b; j++) {
            int e = s->in_idx[j];
            if (e < s->old && s->w[e] <= s->near * s->w0[e]) room += s->w[e];
        }
        take = over < room ? over : room;
        for (int j = a; j < b && room > 0; j++) {
            int e = s->in_idx[j];
            if (e < s->old && s->w[e] <= s->near * s->w0[e]) {
                double give = take * s->w[e] / room;
                s->w[e] -= give; s->given[e] += give;
            }
        }
        over -= take;
    }
"""
STEP = "double much = busy ? 1.0"
MOST = "much * part * s->eta * s->w0[e], c = s->cap * s->w0[e];"
HIGHER = MOST.replace("s->cap", "(busy && s->most_w > 0 ? s->most_w : s->cap)")
FIELD = """    double most_w;  /* > 0: how far teaching raises a link, x its first weight */
    double step;              /* how much one taught firing adds, today's 1 */
    double near;              /* > 0: links that carry nothing make room first */
    double *top;              /* how far teaching can raise a unit's total; NULL: not at all */
"""
SET = """void sim_near(Sim *s, double near) { s->near = near; }
void sim_step(Sim *s, double step, double most) { s->step = step; s->most_w = most; }
void sim_wide(Sim *s, double wide, int taught) {
    if (taught) s->top = calloc(s->n, 8);
    for (int u = 0; u < s->n; u++) *(taught ? s->top + u : s->budget + u) = wide * s->budget[u];
}
"""


def install() -> None:
    """The library of seats.py with the one change; without ``near`` it is that library."""
    plain = split.install

    def more(edits: list[tuple[str, str]], _: str) -> None:
        start = "void sim_start("
        if sum(new.count(start) for _, new in edits) != 1:
            raise RuntimeError("grow.py changed")
        edits = [(old, new.replace(start, SET + start)) for old, new in edits]
        gone = "free(s->asked);"
        edits = [(old, new.replace(gone, gone + " free(s->top);")) for old, new in edits]
        if sum(new.count(STEP) for _, new in edits) != 1:
            raise RuntimeError("seats.py changed")
        edits = [(old, new.replace(STEP, "double much = busy ? s->step")) for old, new in edits]
        edits += [(MOST, HIGHER), (OVER, RAISE + OVER + FIRST), (seats.FIELD, FIELD + seats.FIELD)]
        plain(edits, "yields")
        split.fast._lib.seats = True  # type: ignore[attr-defined]

    split.install = more
    try:
        SEATS_INSTALL()
    finally:
        split.install = plain


SEATS_INSTALL, TOUCHED = seats.install, seats.touched


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """One life; ``near`` 0 and ``wide`` 1 is today's field. Kept in ``cache`` once it is done."""
    cache, near, wide, by, step, most, (seed, topology, at, own, taught) = args
    kept = f"{'' if step == 1 else f'step{step}-'}{near}-{seed}-{topology}-{len(taught)}.npz"
    kept = f"most{most}-{kept}" if most else kept
    kept = Path(cache) / (kept if wide == 1 else f"{by}{wide}-{kept}")
    if not kept.exists():

        def touched(live: Any, *a: Any) -> None:
            TOUCHED(live, *a)
            live.lib.sim_near(live.ptr, ct.c_double(near))
            live.lib.sim_wide(live.ptr, ct.c_double(wide), by == "taught")
            live.lib.sim_step(live.ptr, ct.c_double(step), ct.c_double(most))

        seats.install, seats.touched = install, touched
        try:
            looks, counts = hour.rounds(seed, topology, at, own, taught, *returns.HOW)
        finally:
            seats.install, seats.touched = SEATS_INSTALL, TOUCHED
        np.savez(kept, looks=looks, counts=counts)
    with np.load(kept) as z:
        return z["looks"], z["counts"]


def run(
    cache: Path, wirings: int, rounds: int, jobs: int, how: tuple[float, float, str, float, float]
) -> dict[str, np.ndarray]:
    cache.mkdir(parents=True, exist_ok=True)
    with np.load(FROM) as z:
        wiring, at, orders = (z[k][:wirings] for k in ("wiring", "at", "orders"))
    with Pool(jobs) as pool:
        found = full.find(pool, range(wiring[0], wiring[-1] + 1), jobs, wirings)
        if list(found) != wiring.tolist() or any(
            (found[t][0] != a).any() for t, a in zip(wiring, at, strict=True)
        ):
            raise RuntimeError("these are not the wirings of experiment 8")
        taught = [[tuple(map(int, x)) for x in o[:rounds]] for o in orders]
        todo = [
            (str(cache), *how, (SEED, int(t), *found[t], o))
            for t, o in zip(wiring, taught, strict=True)
        ]
        got = pool.map(life, todo, chunksize=1)
    return {
        "looks": np.array([g[0] for g in got]),
        "counts": np.array([g[1] for g in got]),
        "orders": orders[:, :rounds],
        "wiring": wiring,
    }


def measures(looks: np.ndarray, orders: np.ndarray) -> dict[str, np.ndarray]:
    lead = hour.leads(looks, orders)
    put, first = lead[..., 1] - lead[..., 0], hour.first(looks, orders)
    out = {"first taught": put[:, 0], "first new taught": put[:, 1]}
    after = np.array([hour.lead(m[1, 1], o[0]) for m, o in zip(looks, orders, strict=True)])
    out |= {"first, before the new one": first[:, 1], "first, after it": after}
    out |= {"first, lost to the new one": first[:, 1] - after}
    if looks.shape[1] == wider.ROUNDS:
        out |= {"left ~20 min later": first[:, wider.LONG].mean(1)}
        out |= {"new ones, late": put[:, wider.NEW].mean(1)}
    return out


def table(raw: dict[str, np.ndarray]) -> str:
    def said(x: np.ndarray) -> str:
        return "{:6.1f} [{:5.1f}, {:5.1f}]".format(*(100 * v for v in amount.interval(x, 0.95)))

    n, rounds = raw["looks"].shape[:2]
    with np.load(FROM) as z:
        plain = measures(z["looks"][:n, 0, :rounds], raw["orders"])
    new = measures(raw["looks"], raw["orders"])
    head = f"{n} wirings, {rounds} rounds"
    lines = [f"{head:33}{'today':25}{'changed':25}difference"]
    for k in plain:
        lines.append(f"{k:28}{said(plain[k])}   {said(new[k])}   {said(new[k] - plain[k])}")
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--wirings", type=int, default=24)
    p.add_argument("--rounds", type=int, default=hour.ROUNDS)
    p.add_argument("--near", type=float, default=NEAR)
    p.add_argument("--wide", type=float, default=1.0)
    p.add_argument("--taught", dest="by", action="store_const", const="taught", default="wide")
    p.add_argument("--step", type=float, default=1.0)
    p.add_argument("--most", type=float, default=0.0, help="0: as today, three times")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--cache", type=Path, default=Path("/tmp/yielding"))
    p.add_argument("--out", type=Path, default=HERE / "exp9/near_27.npz")
    a = p.parse_args()
    if a.run:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        how = (a.near, a.wide, a.by, a.step, a.most)
        np.savez_compressed(a.out, **run(a.cache, a.wirings, a.rounds, a.jobs, how))
    with np.load(a.out) as z:
        print(table(dict(z)))


if __name__ == "__main__":
    main()
