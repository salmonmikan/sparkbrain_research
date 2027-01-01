#!/usr/bin/env python3
# ruff: noqa: E402, I001
"""Every unused link of a used unit fades a quarter as fast. Does an order that comes back after
gaps of up to 20 minutes last until the next time, and do new orders go in as well as before?

    python research/link-seats/code/slower.py --out DIR --keep LIVES
    python research/link-seats/code/slower.py --out DIR --check    # summary.json from raw.npz

Rounds, looks, orders and the judged rounds are those of wider.py. ``plain``: the field as it was,
a unit's clock moves on by 30 s at each firing the stimulus caused. ``slow``: by 7.5 s, whatever
the link was taught. Both are taught exactly the same. Lines: ../notes/exp8_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import returns
import wider
import hour

import amount
from full import CYCLES, LOOKS, WIDTH, find, order
from wider import LONG, NEW, ROUNDS

NEEDED, LEVEL = 80, 1 - 0.05 / 4
FRESH, SEED = (15361, 15601), 6100
SLOWER = 4  # times as slowly. A larger step of the clock is a faster fading
LESS = 0.04  # so much less of a new order may go in
ARMS = {
    "plain": returns.HOW,
    "slow": (returns.HOW[0], (returns.FIELD[0] / SLOWER, *returns.FIELD[1:])),
}


def collect(
    topologies: range, seed: int, jobs: int, needed: int, keep: str | None
) -> dict[str, np.ndarray]:
    with Pool(jobs) as pool:
        found = find(pool, topologies, jobs, needed)
        taught = {t: wider.drawn(seed, t, found[t][0]) for t in found}
        young = {t: [taught[t][i] for i in NEW] for t in found}
        todo: list[tuple[Any, ...]] = [(t, a, taught[t]) for t in found for a in ARMS]
        todo += [(t, (a, x), [x]) for t in found for a in ARMS for x in sorted(set(young[t]))]
        sent = [
            (keep, (seed, t, *found[t], o, ARMS[a if isinstance(a, str) else a[0]]))
            for t, a, o in todo
        ]
        lives = pool.map(returns.life, sent, chunksize=1)
        got = dict(zip([x[:2] for x in todo], lives, strict=True))
    return {
        "looks": np.array([[got[t, a][0] for a in ARMS] for t in found]),
        "counts": np.array([[got[t, a][1] for a in ARMS] for t in found]),
        "newborn": np.array(
            [[[got[t, (a, x)][0][0] for x in young[t]] for a in ARMS] for t in found]
        ),
        "orders": np.array([taught[t] for t in found]),
        "wiring": np.array(list(found)),
        "tried": np.array(max(found) - topologies[0] + 1),
        "at": np.array([found[t][0] for t in found]),
    }


def summarise(raw: dict[str, np.ndarray]) -> dict[str, Any]:
    """Every wiring is one value; t intervals over wirings."""
    taught = raw["orders"]
    out: dict[str, Any] = {"wirings": len(taught), "tried": int(raw["tried"])}
    curves: dict[str, list[float]] = {}
    takes: dict[str, np.ndarray] = {}
    left: dict[str, np.ndarray] = {}
    for i, a in enumerate(ARMS):
        run = hour.leads(raw["looks"][:, i], taught)
        first = hour.first(raw["looks"][:, i], taught)
        fresh = hour.leads(raw["newborn"][:, i], taught[:, NEW])
        gain, young = run[..., 1] - run[..., 0], (fresh[..., 1] - fresh[..., 0]).mean(1)
        takes[a], left[a] = gain[:, NEW].mean(1), first[:, LONG].mean(1)
        half = left[a] - first[:, 0] / 2
        out |= {f"{k}_{a}": amount.interval(x, LEVEL) for k, x in {
            "late": takes[a],
            "young": young,
            "learns": takes[a] - young / 2,
            "just_after": first[:, 0],
            "left": left[a],
            "remembers": half,
        }.items()}  # fmt: skip
        out[f"both_met_in_{a}"] = int(((takes[a] > young / 2) & (half > 0)).sum())
        out[f"full_{a}"] = round(float(raw["counts"][:, i, -1, 0].mean()), 4)
        curves[f"gain_{a}"] = [round(float(x), 4) for x in gain.mean(0)]
        curves[f"first_{a}"] = [round(float(x), 4) for x in first.mean(0)]
    out["keeps_more"] = amount.interval(left["slow"] - left["plain"], LEVEL)
    out["takes_more"] = amount.interval(takes["slow"] - takes["plain"], LEVEL)
    out["no_less_goes_in"] = amount.interval(takes["slow"] - takes["plain"] + LESS, LEVEL)
    return out | {"curves": curves, "verdict": judge(out)}


def judge(out: dict[str, Any]) -> dict[str, Any]:
    """The lines of the plan."""
    lines = {k: hour.said(out[k]) for k in ("keeps_more", "no_less_goes_in")}
    both = set(lines.values())
    answer = "all" if both == {"met"} else "not all" if "missed" in both else "open"
    # is half of what was just taught left, and does half as much go in as in a newborn field of
    # the same kind. Always said beside the answer, but not part of it
    beside = {"remembers": "remembers_slow", "learns": "learns_slow"}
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
        "command": f"python research/link-seats/code/slower.py --out {where} {ends}",
        "seeds": [a.seed],
        "config": {
            "fields": {k: list(map(str, v[1])) for k, v in ARMS.items()}, "slower": SLOWER,
            "less": LESS, "returns": wider.RETURNS, "rounds": ROUNDS, "long": LONG, "new": NEW,
            "cycles": CYCLES, "level": LEVEL, "width": WIDTH, "looks": LOOKS, "inhibition": 2.0,
        },
        "raw": [f"{where}/raw.npz"],
    })  # fmt: skip
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
