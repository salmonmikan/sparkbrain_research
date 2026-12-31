#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""An hour of resting and being taught in turn: does a field go on taking new orders in, and
does it still know the first one at the end?

    python research/link-seats/code/hour.py --out DIR
    python research/link-seats/code/hour.py --out DIR --check    # summary.json from raw.npz

The field, the places and the looks are those of full.py (arm "back"). A round is two minutes of
rest, a look, an order taught as in full.py, and a look. The first round teaches an order over
three of the six places. Every later round teaches one over the other three, by lot, never the
same twice running: nothing taught later contradicts the first order. ``ARMS`` differ in how the
use of a link fades and in where old links go. For each arm there are also newborn fields of one
round, taught the order of each of the last rounds. Lines: ../notes/exp3_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from collections.abc import Callable, Iterable
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import full
from full import CYCLES, LOOKS, PHYSICS, PLACES, REST_MS, RULE, SETTLE_MS, SLOT_MS, WIDTH
from full import lead, order

import amount
import seats
from fast import FastLive
from grown import WIDE
from rule import UsePlasticity
from seats import grow
from sparkbrain.runtime import poke

PAUSE_MS, ROUNDS, LATE = 120_000, 27, 8  # 27 rounds of 2 min 15 s; the last 8 are judged
NEEDED, LEVEL = 40, 1 - 0.05 / 6  # two lines for each of two arms, and two differences
# old links go home, use fades with, what holds the ground fades with (seats.reopen)
ARMS: dict[str, tuple[bool, float, float]] = {
    "today": (False, math.inf, math.inf),
    "both": (True, 10_000.0, math.inf),
}


def drawn(seed: int, topology: int, at: list[int], n: int) -> list[tuple[int, ...]]:
    """The first order, then ``n - 1`` over the other three places."""
    first, _ = full.orders(seed, topology, at)
    others = list(itertools.permutations(sorted(set(range(PLACES)) - set(first.tolist()))))
    rng = np.random.default_rng([10, seed, topology])
    out = [tuple(first.tolist())]
    while len(out) < n:
        o = others[rng.integers(len(others))]
        if o != out[-1]:
            out.append(o)
    return out


def rounds(
    seed: int,
    topology: int,
    at: list[int],
    own: list[Any],
    taught: list[Any],
    how: tuple[bool, float, float],
    touch: tuple[Any, ...] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Looks (round, before or after its order) and what the links have come to. ``touch``: what
    seats.touched is given, for the arms of touch.py."""
    seats.install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    ms = SETTLE_MS + len(taught) * (PAUSE_MS + SLOT_MS)
    live = FastLive(PHYSICS, 1_000_000 + seed, UsePlasticity(WIDE), ms, topology)
    grow.use(live, ref.src, ref.dst, ref.w, grow.Growth(most=8), seed, WIDTH)
    live.lib.sim_apart(live.ptr)
    seats.use(live, 0.01, False, seed)
    seats.reopen(live, *how)
    if touch is not None:
        seats.touched(live, touch[0], seed, *touch[1:])
    live.switch(RULE)
    live.run(SETTLE_MS)
    looks, counts = [], []
    for o in taught:
        live.run(PAUSE_MS)
        looks.append(full.look(seed, topology, at, own, live))
        kicks = [
            (40.0 * i, r, c) for i, p in enumerate(o) for _, r, c in poke(range(at[p], at[p] + 4))
        ]
        for _ in range(CYCLES):
            live.inject(kicks)
            live.run(500)
        live.run(REST_MS)
        looks.append(full.look(seed, topology, at, own, live))
        births, back, _ = seats.seen(live)
        row = [(births >= 8).mean(), births.sum(), back]
        counts.append(row if touch is None else [*row, seats.teaching(live)])
    return np.array(looks).reshape(len(taught), 2, PLACES, PLACES), np.array(counts)


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    seed, topology, at, own, taught, (how, *touch) = args
    return rounds(seed, topology, at, own, taught, how, *touch)


def collect(
    topologies: range, seed: int, jobs: int, needed: int, n: int, arms: dict[str, Any],
    young: dict[str, Any],
) -> dict[str, Any]:  # fmt: skip
    """``arms``: what ``rounds`` is given after the orders, for each arm. ``young``: the same,
    for arms of which only the newborn fields are run."""
    every = arms | young
    with Pool(jobs) as pool:
        found = full.find(pool, topologies, jobs, needed)
        orders = {t: drawn(seed, t, found[t][0], n) for t in found}
        todo: list[tuple[str, int, str, list[Any]]] = []
        for t, o in orders.items():
            todo += [("hour", t, a, o) for a in arms]
            todo += [("newborn", t, a, [x]) for a in every for x in sorted(set(o[-LATE:]))]
        # the long ones first, so that no core is left waiting at the end
        todo.sort(key=lambda x: -len(x[3]))
        sent = [(seed, t, *found[t], o, every[a]) for _, t, a, o in todo]
        got = dict(zip([(k, t, a, *o[:1]) for k, t, a, o in todo],
                       pool.map(life, sent, chunksize=1), strict=True))  # fmt: skip
    use = list(found)

    def new(t: int, a: str) -> list[np.ndarray]:
        return [got["newborn", t, a, x][0][0] for x in orders[t][-LATE:]]

    more = {"young": np.array([[new(t, a) for a in young] for t in use])} if young else {}
    return more | {
        "looks": np.array([[got["hour", t, a, orders[t][0]][0] for a in arms] for t in use]),
        "counts": np.array([[got["hour", t, a, orders[t][0]][1] for a in arms] for t in use]),
        "newborn": np.array([[new(t, a) for a in arms] for t in use]),
        "orders": np.array([orders[t] for t in use]),
        "wiring": np.array(use),
        "tried": np.array(max(use) - topologies[0] + 1),
        "at": np.array([found[t][0] for t in use]),
    }


def leads(looks: np.ndarray, taught: np.ndarray) -> np.ndarray:
    """Lead of each round's order before and after it was taught: (wiring, round, 2)."""
    return np.array([
        [[lead(m, o) for m in two] for two, o in zip(rounds_, orders, strict=True)]
        for rounds_, orders in zip(looks, taught, strict=True)
    ])  # fmt: skip


def first(looks: np.ndarray, taught: np.ndarray) -> np.ndarray:
    """Lead of the first order just after it was taught, then before each later round."""
    return np.array([
        [lead(own[0, 1], o[0]), *(lead(m, o[0]) for m in own[1:, 0])]
        for own, o in zip(looks, taught, strict=True)
    ])  # fmt: skip


def by_arm(
    raw: dict[str, np.ndarray], arms: Iterable[str], level: float
) -> tuple[dict[str, Any], dict[str, Any], dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Every wiring is one value; t intervals over wirings. Also the curves, and for each arm
    what goes in late and what is left of the first order, wiring by wiring."""
    looks, taught = raw["looks"], raw["orders"]
    out: dict[str, Any] = {"wirings": len(looks), "tried": int(raw["tried"])}
    late: dict[str, np.ndarray] = {}
    kept_half: dict[str, np.ndarray] = {}
    curves: dict[str, list[float]] = {}
    for i, a in enumerate(arms):
        run = leads(looks[:, i], taught)
        gain = run[..., 1] - run[..., 0]
        fresh = leads(raw["newborn"][:, i], taught[:, -LATE:])
        late[a], young = gain[:, -LATE:].mean(1), (fresh[..., 1] - fresh[..., 0]).mean(1)
        kept = first(looks[:, i], taught)
        lines = {
            "late": late[a],
            "young": young,
            "learns": late[a] - young / 2,
            "just_after": kept[:, 0],
            "at_end": kept[:, -LATE:].mean(1),
            "remembers": kept[:, -LATE:].mean(1) - kept[:, 0] / 2,
        }
        kept_half[a] = lines["remembers"]
        out |= {f"{k}_{a}": amount.interval(x, level) for k, x in lines.items()}
        out[f"both_met_in_{a}"] = int(((lines["learns"] > 0) & (lines["remembers"] > 0)).sum())
        curves[f"gain_{a}"] = [round(float(x), 4) for x in gain.mean(0)]
        curves[f"first_{a}"] = [round(float(x), 4) for x in kept.mean(0)]
        out[f"full_{a}"] = round(float(raw["counts"][:, i, -1, 0].mean()), 4)
    return out, curves, late, kept_half


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    out, curves, late, kept_half = by_arm(raw, ARMS, LEVEL)
    out["takes_in_more"] = amount.interval(late["both"] - late["today"], LEVEL)
    out["keeps_less"] = amount.interval(kept_half["today"] - kept_half["both"], LEVEL)
    return out | {"curves": curves, "verdict": judge(out)}


def said(x: list[float]) -> str:
    return "met" if x[1] > 0 else "missed" if x[2] < 0 else "undecided"


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    lines = {f"{k}_{a}": said(out[f"{k}_{a}"]) for a in ARMS for k in ("learns", "remembers")}
    lines |= {k: said(out[k]) for k in ("takes_in_more", "keeps_less")}
    two = {a: {lines[f"learns_{a}"], lines[f"remembers_{a}"]} for a in ARMS}
    if any(x == {"met"} for x in two.values()):
        answer = "one form does both"
    elif lines["takes_in_more"] == lines["keeps_less"] == "met":
        answer = "one is had at the price of the other"
    else:
        answer = "open"
    lines["fails"] = [a for a in ARMS if "missed" in two[a]]
    return lines | {"answer": answer}


def main(
    name: str = "hour",
    about: str | None = __doc__,
    arms: dict[str, Any] | None = None,
    summing: Callable[[dict[str, np.ndarray]], dict[str, Any]] = summarise,
    fresh: tuple[int, int, int] = (14401, 14521, 5400),
    extra: dict[str, Any] | None = None,
    level: float = LEVEL,
    young: dict[str, Any] | None = None,
) -> None:
    """``name``, ``arms`` (see collect), ``summing``, ``fresh``, ``extra`` (added to the
    config) and ``level`` (that of ``summing``) are touch.py's when that is what runs."""
    arms = arms or {k: (x,) for k, x in ARMS.items()}
    p = argparse.ArgumentParser(description=about)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topologies", type=int, nargs=2, default=fresh[:2], help="first, last+1")
    p.add_argument("--seed", type=int, default=fresh[2])
    p.add_argument("--needed", type=int, default=NEEDED)
    p.add_argument("--rounds", type=int, default=ROUNDS)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summing(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    raw = collect(range(*a.topologies), a.seed, a.jobs, a.needed, a.rounds, arms, young or {})
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = summing(raw)
    where = order.exp1.shown(a.out)
    ends = f"--topologies {a.topologies[0]} {a.topologies[1]} --seed {a.seed} --needed {a.needed}"
    ends += f" --rounds {a.rounds}"
    config = {"arms": {k: [x[0][0], *map(str, x[0][1:])] for k, x in arms.items()}}
    config |= {"rounds": a.rounds, "late": LATE, "cycles": CYCLES, "level": level}
    config |= {"width": WIDTH, "looks": LOOKS}
    order.record(a.out, summary, {
        "theme": "link-seats",
        "command": f"python research/link-seats/code/{name}.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": config | {"inhibition": 2.0} | (extra or {}),
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
