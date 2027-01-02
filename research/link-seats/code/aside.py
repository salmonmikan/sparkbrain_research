#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""Why does an order get weaker when a new one that shares a place with it is taught, and what does
it cost to stop that?

    python research/link-seats/code/aside.py --out DIR --keep LIVES
    python research/link-seats/code/aside.py --out DIR --check    # summary.json from raw.npz

Two rounds of wider.py: rest, the first order, rest, a new order on one of its places. ``plain``:
the field as it was. In it every link keeps a ledger of what it gained by being used, lost by
fading, and lost by being pushed aside when a neighbour was strengthened. After the new order the
field is looked at again with the links that it left weaker put back: all of them (``back``), as far
as they were pushed aside (``unpushed``), as far as they faded (``unfaded``), only those that run
from a place of the first order to a later one (``route``), and only the rest (``others``).
``room``: teaching may raise a unit's total by half, so it pushes less.
Lines: ../notes/exp9_plan_20270102.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import hour
import amount
import numpy as np

import ctypes as ct
import full
import returns
import seats
import why
import wider
import yielding
from full import CYCLES, LOOKS, PHYSICS, WIDTH, lead, order

NEEDED, LEVEL = 120, 1 - 0.05 / 5
FRESH, SEED = (15601, 16001), 6200
ARMS = {"plain": 1.0, "room": 1.5}  # how far teaching raises a unit's total
SETS = ("before", "after", "back", "unpushed", "unfaded", "route", "others", "again")
FADED, PUSHED = 1, 2  # rows of the ledger


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Looks around both lessons, and the looks at the made-up fields of ``plain``."""
    keep, arm, (seed, topology, at, own, taught) = args
    kept = Path(keep) / f"{arm}-{seed}-{topology}.npz" if keep else None
    if kept and kept.exists():
        with np.load(kept) as z:
            return z["looks"], z["made"]
    seen: list[Any] = []
    look, learned = full.look, full.keep.learned

    def noting(s: int, t: int, a: Any, o: Any, live: Any) -> np.ndarray:
        seen.append((*why.links(live, t), sorted(learned(live, t, PHYSICS)[0]), live.new.copy()))
        return look(s, t, a, o, live)

    def touched(live: Any, *a: Any) -> None:
        yielding.TOUCHED(live, *a)
        live.lib.sim_near(live.ptr, ct.c_double(0))
        live.lib.sim_wide(live.ptr, ct.c_double(ARMS[arm]), arm == "room")
        live.lib.sim_step(live.ptr, ct.c_double(1), ct.c_double(0))

    full.look, seats.install, seats.touched = noting, yielding.install, touched
    try:
        looks = hour.rounds(seed, topology, at, own, taught, *returns.HOW)[0]
    finally:
        full.look, seats.install, seats.touched = look, yielding.SEATS_INSTALL, yielding.TOUCHED
    (was, d0, l0, *_), (now, d1, l1, keys, pairs) = seen[2], seen[3]
    made = []
    if arm == "plain":
        # a born link that gets too weak is let go: it is in ``was`` and no longer in ``now``
        every, delay = sorted(was.keys() | now.keys()), d0 | d1
        put = {k: max(was.get(k, 0.0) - now.get(k, 0.0), 0.0) for k in every}
        gone = np.maximum((l1 - l0)[[FADED, PUSHED]], 0)
        part = gone[1] / np.maximum(gone.sum(0), 1e-12)
        pushed = dict(zip([*keys, *map(tuple, pairs.tolist())], part, strict=True))
        place = {u: i for i, x in enumerate(taught[0]) for u in own[x].tolist()}
        path = {k for k in every if place.get(k[0], 9) < place.get(k[1], -1)}
        shares = (
            lambda _: 1.0,
            lambda k: pushed[k],
            lambda k: 1.0 - pushed[k],
            lambda k: float(k in path),
            lambda k: float(k not in path),
            lambda _: 0.0,  # the field after, as a check
        )
        try:
            for share in shares:
                w = {k: now.get(k, 0.0) + put[k] * share(k) for k in every}
                born = np.array([(*k, w[k], delay[k]) for k in every if k in delay and w[k] > 0])
                full.keep.learned = lambda *_, w=w, b=born: ({k: w[k] for k in keys}, b)
                made.append(look(seed, topology, at, own, None))
        finally:
            full.keep.learned = learned
    out = looks, np.array(made)
    if kept:
        np.savez(kept, looks=out[0], made=out[1])
    return out


def collect(
    topologies: range, seed: int, jobs: int, needed: int, keep: str | None
) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = full.find(pool, topologies, jobs, needed)
        taught = {t: wider.drawn(seed, t, found[t][0])[:2] for t in found}
        todo = [(keep, a, (seed, t, *found[t], taught[t])) for t in found for a in ARMS]
        got = pool.map(life, todo, chunksize=1)
    n = len(ARMS)
    return {
        "looks": np.array([[x[0] for x in got[i : i + n]] for i in range(0, len(got), n)]),
        "made": np.array([x[1] for x in got[::n]]),
        "orders": np.array([taught[t] for t in found]),
        "wiring": np.array(list(found)),
        "tried": np.array(max(found) - topologies[0] + 1),
        "at": np.array([found[t][0] for t in found]),
    }


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    out: dict[str, Any] = {"wirings": len(raw["orders"]), "tried": int(raw["tried"])}
    first, new = raw["orders"][:, 0], raw["orders"][:, 1]

    def leads(looks: np.ndarray, which: np.ndarray) -> np.ndarray:
        return np.array([lead(m, o) for m, o in zip(looks, which, strict=True)])

    got: dict[str, np.ndarray] = {}
    for i, a in enumerate(ARMS):
        m = raw["looks"][:, i]
        got |= {
            f"before_{a}": leads(m[:, 1, 0], first),
            f"after_{a}": leads(m[:, 1, 1], first),
            f"first_in_{a}": leads(m[:, 0, 1], first) - leads(m[:, 0, 0], first),
            f"new_in_{a}": leads(m[:, 1, 1], new) - leads(m[:, 1, 0], new),
        }
        got[f"lost_{a}"] = got[f"before_{a}"] - got[f"after_{a}"]
    for i, s in enumerate(SETS[2:]):
        got[s] = leads(raw["made"][:, i], first)
    out["again_differs"] = float(np.abs(got.pop("again") - got["after_plain"]).max())
    got |= {
        "loses": got["lost_plain"],
        "won_back": got["back"] - got["after_plain"],
        "by_route": got["route"] - got["after_plain"],
        "by_others": got["others"] - got["after_plain"],
        "others_not_route": got["others"] - got["route"],
        "pushed": got["unpushed"] - got["after_plain"],
        "faded": got["unfaded"] - got["after_plain"],
        "faded_not_pushed": got["unfaded"] - got["unpushed"],
        "room_keeps": got["lost_plain"] - got["lost_room"],
        "room_costs": got["new_in_plain"] - got["new_in_room"],
        "more_left_with_room": got["after_room"] - got["after_plain"],
    }
    out |= {k: amount.interval(x, LEVEL) for k, x in got.items()}
    return out | {"verdict": judge(out)}


WHY, PRICE = ("loses", "faded", "others_not_route"), ("room_keeps", "room_costs")


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan. Two answers: why it gets weaker, and the price of stopping that."""
    lines = {k: hour.said(out[k]) for k in (*WHY, *PRICE)}

    def answer(names: tuple[str, ...]) -> str:
        got = {lines[k] for k in names}
        return "yes" if got == {"met"} else "no" if "missed" in got else "open"

    return lines | {"why": answer(WHY), "price": answer(PRICE)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topologies", type=int, nargs=2, default=FRESH, help="first, last+1")
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--needed", type=int, default=NEEDED)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--keep", help="a folder for finished lives; the same call goes on from them")
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    a = p.parse_args()
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z))))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    if a.keep:
        Path(a.keep).mkdir(parents=True, exist_ok=True)
    raw = collect(range(*a.topologies), a.seed, a.jobs, a.needed, a.keep)
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = summarise(raw)
    where = order.exp1.shown(a.out)
    ends = f"--topologies {a.topologies[0]} {a.topologies[1]} --seed {a.seed} --needed {a.needed}"
    order.record(a.out, summary, {
        "theme": "link-seats",
        "command": f"python research/link-seats/code/aside.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": {
            "field": list(map(str, returns.HOW[1])), "arms": ARMS, "sets": SETS, "rounds": 2,
            "cycles": CYCLES, "level": LEVEL, "width": WIDTH, "looks": LOOKS, "inhibition": 2.0,
        },
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
