#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""The first order comes back after longer and longer gaps (7, 11, 20, 20 minutes). Does it last
until the next time, if a link that is taught again after a gap fades more slowly from then on?

    python research/link-seats/code/wider.py --out DIR --keep LIVES
    python research/link-seats/code/wider.py --out DIR --check    # summary.json from raw.npz

Rounds, looks, field and new orders are those of returns.py. ``plain``: the field as it was.
``again``: with that rule (seats.touched). Both are taught exactly the same. Lines:
../notes/exp7_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import returns
import hour

import amount
import seats
from full import CYCLES, LOOKS, WIDTH, find, order

ROUNDS, RETURNS = 27, (3, 8, 17, 26)  # the rounds, from 0, in which the first order is back
LONG = [*range(13, 18), *range(22, 27)]  # looks in the later half of both 20-minute gaps
NEW = [i for i in range(18, ROUNDS) if i not in RETURNS]  # judged new orders
NEEDED, LEVEL = 60, 1 - 0.05 / 4
FRESH, SEED = (15161, 15361), 6000
SLOWER = 0.25  # as fast as before
ARMS = {"plain": returns.HOW, "again": (returns.HOW[0], (*returns.FIELD, SLOWER))}


def drawn(seed: int, topology: int, at: list[int]) -> list[tuple[int, ...]]:
    never = returns.drawn(seed, topology, at, ROUNDS)[False]
    return [never[0] if i in RETURNS else o for i, o in enumerate(never)]


def collect(
    topologies: range, seed: int, jobs: int, needed: int, keep: str | None
) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = find(pool, topologies, jobs, needed)
        taught = {t: drawn(seed, t, found[t][0]) for t in found}
        todo: list[tuple[Any, ...]] = [
            (t, a, taught[t], how) for t in found for a, how in ARMS.items()
        ]
        # one round teaches nothing anew: the newborn fields of both arms are the same
        young = {t: [taught[t][i] for i in NEW] for t in found}
        todo += [(t, x, [x], returns.HOW) for t in found for x in sorted(set(young[t]))]
        sent = [(keep, (seed, t, *found[t], o, how)) for t, _, o, how in todo]
        lives = pool.map(returns.life, sent, chunksize=1)
        got = dict(zip([x[:2] for x in todo], lives, strict=True))
    return {
        "looks": np.array([[got[t, a][0] for a in ARMS] for t in found]),
        "counts": np.array([[got[t, a][1] for a in ARMS] for t in found]),
        "newborn": np.array([[got[t, x][0][0] for x in young[t]] for t in found]),
        "orders": np.array([taught[t] for t in found]),
        "wiring": np.array(list(found)),
        "tried": np.array(max(found) - topologies[0] + 1),
        "at": np.array([found[t][0] for t in found]),
    }


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    taught = raw["orders"]
    out: dict[str, Any] = {"wirings": len(taught), "tried": int(raw["tried"])}
    fresh = hour.leads(raw["newborn"], taught[:, NEW])
    young = (fresh[..., 1] - fresh[..., 0]).mean(1)
    out["young"] = amount.interval(young, LEVEL)
    curves: dict[str, list[float]] = {}
    takes: dict[str, np.ndarray] = {}
    left: dict[str, np.ndarray] = {}
    for i, a in enumerate(ARMS):
        run = hour.leads(raw["looks"][:, i], taught)
        first = hour.first(raw["looks"][:, i], taught)
        gain = run[..., 1] - run[..., 0]
        takes[a], left[a] = gain[:, NEW].mean(1), first[:, LONG].mean(1)
        half = left[a] - first[:, 0] / 2
        out |= {f"{k}_{a}": amount.interval(x, LEVEL) for k, x in {
            "late": takes[a],
            "learns": takes[a] - young / 2,
            "just_after": first[:, 0],
            "left": left[a],
            "remembers": half,
        }.items()}  # fmt: skip
        out[f"both_met_in_{a}"] = int(((takes[a] > young / 2) & (half > 0)).sum())
        out[f"full_{a}"] = round(float(raw["counts"][:, i, -1, 0].mean()), 4)
        curves[f"gain_{a}"] = [round(float(x), 4) for x in gain.mean(0)]
        curves[f"first_{a}"] = [round(float(x), 4) for x in first.mean(0)]
    out["rule_matters"] = amount.interval(left["again"] - left["plain"], LEVEL)
    out["rule_costs"] = amount.interval(takes["again"] - takes["plain"], LEVEL)
    return out | {"curves": curves, "verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan. ``plain_loses``: without the rule less than half is left."""
    plain = hour.said(out["remembers_plain"])
    lines = {
        "plain_loses": {"met": "missed", "missed": "met"}.get(plain, plain),
        "rule_matters": hour.said(out["rule_matters"]),
    }
    both = set(lines.values())
    answer = "all" if both == {"met"} else "not all" if "missed" in both else "open"
    # with the rule: is half left, and does half as much go in as in a newborn field. Always said
    # beside the answer, but not part of it
    beside = {"remembers": "remembers_again", "learns": "learns_again"}
    return lines | {k: hour.said(out[x]) for k, x in beside.items()} | {"answer": answer}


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
        "command": f"python research/link-seats/code/wider.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": {
            "field": list(map(str, returns.FIELD)), "slower": SLOWER, "gap_ms": seats.AGAIN_MS,
            "returns": RETURNS, "rounds": ROUNDS, "long": LONG, "new": NEW, "cycles": CYCLES,
            "level": LEVEL, "width": WIDTH, "looks": LOOKS, "inhibition": 2.0,
        },
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
