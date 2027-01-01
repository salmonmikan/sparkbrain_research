#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""An hour in which the first order comes back every third round, or never: does what comes back
stay, is what never comes back forgotten, and do new orders go on going in.

    python research/link-seats/code/returns.py --out DIR --keep LIVES
    python research/link-seats/code/returns.py --out DIR --check    # summary.json from raw.npz

Rounds and looks are those of hour.py, the field is ``told`` of knows.py. Every new order shares
one place with the first, by lot, and takes two of the other three. ``gone``: the first order is
taught once. ``back``: it is taught again every third round. The judged new orders are the same in
both. Lines: ../notes/exp6_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import hour

import amount
import touch
from full import CYCLES, LOOKS, PLACES, WIDTH, find, order, orders

EVERY, ROUNDS, LATE = 3, 27, 9  # the last nine rounds are judged: three returns, six new orders
NEEDED, LEVEL = 60, 1 - 0.05 / 4
FRESH, SEED = (14981, 15161), 5900
FIELD: tuple[Any, ...] = (touch.TICK_MS, True, True, "told")
HOW = (hour.ARMS["both"], FIELD)  # what the field is given (hour.life)
ARMS = {"gone": False, "back": True}  # whether the first order comes back


def drawn(seed: int, topology: int, at: list[int], n: int) -> dict[bool, list[tuple[int, ...]]]:
    """What is taught, round by round, when the first order never comes back and when it does."""
    first = orders(seed, topology, at)[0].tolist()
    rest = sorted(set(range(PLACES)) - set(first))
    rng = np.random.default_rng([13, seed, topology])
    never = [tuple(first)]
    while len(never) < n:
        o = [first[rng.integers(3)], *rng.choice(rest, 2, replace=False).tolist()]
        rng.shuffle(o)
        if tuple(o) != never[-1]:
            never.append(tuple(o))
    return {False: never, True: [o if i % EVERY else never[0] for i, o in enumerate(never)]}


def late(n: int, new: bool) -> list[int]:
    """The judged rounds in which something new is taught, or in which the first comes back."""
    return [i for i in range(n - LATE, n) if bool(i % EVERY) == new]


def life(job: tuple[str | None, tuple[Any, ...]]) -> tuple[np.ndarray, np.ndarray]:
    """hour.life, but a life already on disk is not run again: a stop costs little."""
    keep, args = job
    if keep is None:
        return hour.life(args)
    path = Path(keep) / hashlib.sha256(repr(args).encode()).hexdigest()
    if not path.exists():
        part = path.with_suffix(".part")
        part.write_bytes(pickle.dumps(hour.life(args)))
        part.replace(path)
    return pickle.loads(path.read_bytes())


def collect(
    topologies: range, seed: int, jobs: int, needed: int, n: int, keep: str | None
) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = find(pool, topologies, jobs, needed)
        taught = {t: drawn(seed, t, found[t][0], n) for t in found}
        todo: list[tuple[Any, ...]] = [
            (t, a, taught[t][back], HOW) for t in found for a, back in ARMS.items()
        ]
        # one round teaches nothing twice: the newborn fields of both arms are the same
        young = {t: [taught[t][True][i] for i in late(n, True)] for t in found}
        todo += [(t, x, [x], HOW) for t in found for x in sorted(set(young[t]))]
        sent = [(keep, (seed, t, *found[t], o, how)) for t, _, o, how in todo]
        got = dict(zip([x[:2] for x in todo], pool.map(life, sent, chunksize=1), strict=True))
    return {
        "looks": np.array([[got[t, a][0] for a in ARMS] for t in found]),
        "counts": np.array([[got[t, a][1] for a in ARMS] for t in found]),
        "newborn": np.array([[got[t, x][0][0] for x in young[t]] for t in found]),
        "orders": np.array([[taught[t][back] for back in ARMS.values()] for t in found]),
        "wiring": np.array(list(found)),
        "tried": np.array(max(found) - topologies[0] + 1),
        "at": np.array([found[t][0] for t in found]),
    }


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    n = raw["orders"].shape[2]
    new, returns = late(n, True), late(n, False)
    out: dict[str, Any] = {"wirings": len(raw["looks"]), "tried": int(raw["tried"])}
    fresh = hour.leads(raw["newborn"], raw["orders"][:, 0][:, new])
    young = (fresh[..., 1] - fresh[..., 0]).mean(1)
    out["young"] = amount.interval(young, LEVEL)
    curves: dict[str, list[float]] = {}
    left: dict[str, np.ndarray] = {}
    for i, a in enumerate(ARMS):
        run = hour.leads(raw["looks"][:, i], raw["orders"][:, i])
        first = hour.first(raw["looks"][:, i], raw["orders"][:, i])
        gain = run[..., 1] - run[..., 0]
        takes, left[a] = gain[:, new].mean(1), first[:, returns].mean(1)
        remembers = left[a] - first[:, 0] / 2
        out |= {f"{k}_{a}": amount.interval(x, LEVEL) for k, x in {
            "late": takes,
            "learns": takes - young / 2,
            "just_after": first[:, 0],
            "left": left[a],
            "remembers": remembers,
        }.items()}  # fmt: skip
        out[f"both_met_in_{a}"] = int(((takes > young / 2) & (remembers > 0)).sum())
        out[f"full_{a}"] = round(float(raw["counts"][:, i, -1, 0].mean()), 4)
        curves[f"gain_{a}"] = [round(float(x), 4) for x in gain.mean(0)]
        curves[f"first_{a}"] = [round(float(x), 4) for x in first.mean(0)]
    out["returning_matters"] = amount.interval(left["back"] - left["gone"], LEVEL)
    return out | {"curves": curves, "verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan. ``forgets``: less than half is left of what never came back."""
    gone = hour.said(out["remembers_gone"])
    lines = {
        "learns": hour.said(out["learns_back"]),
        "forgets": {"met": "missed", "missed": "met"}.get(gone, gone),
        "returning_matters": hour.said(out["returning_matters"]),
    }
    three = set(lines.values())
    answer = "all" if three == {"met"} else "not all" if "missed" in three else "open"
    # how much is left just before a return; not part of the answer
    return lines | {"remembers": hour.said(out["remembers_back"]), "answer": answer}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topologies", type=int, nargs=2, default=FRESH, help="first, last+1")
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--needed", type=int, default=NEEDED)
    p.add_argument("--rounds", type=int, default=ROUNDS)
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
    raw = collect(range(*a.topologies), a.seed, a.jobs, a.needed, a.rounds, a.keep)
    np.savez_compressed(a.out / "raw.npz", **raw)
    summary = summarise(raw)
    where = order.exp1.shown(a.out)
    ends = f"--topologies {a.topologies[0]} {a.topologies[1]} --seed {a.seed}"
    ends += f" --needed {a.needed} --rounds {a.rounds}"
    order.record(a.out, summary, {
        "theme": "link-seats",
        "command": f"python research/link-seats/code/returns.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": {
            "comes_back": ARMS, "field": list(map(str, FIELD)),
            "every": EVERY, "rounds": a.rounds, "late": LATE, "cycles": CYCLES, "level": LEVEL,
            "width": WIDTH, "looks": LOOKS, "inhibition": 2.0,
        },
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
