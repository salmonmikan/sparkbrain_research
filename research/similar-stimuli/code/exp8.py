"""Experiment 8: Sparks that hold back only those for similar stimuli, instead of all.

    python research/similar-stimuli/code/exp8.py --out OUT --seeds 5200 5248 --wirings 501
    python research/similar-stimuli/code/exp8.py --out OUT --check     # recompute from raw

The lives are few (four stimuli) and add (four, then eight more) of exp5.py and exp7.py, with the
rule of exp6.py for narrowing (proven). The arms are whom a newborn Spark and the living ones
hold back (kin.py): all, as so far; alike; none.

At the end of add, on frozen copies of the field, one thing at a time is cut, and the first four
are asked again with the same noise. as_is: nothing. unheld: their born units are no longer held
back by those of the other stimuli. quiet: the born units of the others no longer push the field.
unheld+quiet: both. alone: the others' born units are gone; should be like both.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp7.py, on the path
import exp7

# isort: split
import exp6
import numpy as np
from exp1 import RULE, SMALL, TRIES, boot, load, write_result
from exp3 import ALIKE
from exp5 import FIRST, KINDS, WIRINGS, world
from gather import Gather
from kin import Akin, Kin
from narrow import lib
from near import alter, came, clone
from second import Second

ARMS = {"all": Kin("all"), "alike": Kin("alike"), "none": Kin("none")}
CELLS = (("few", "all"), ("few", "alike"), ("add", "all"), ("add", "alike"), ("add", "none"))
CUTS = ("as_is", "unheld", "quiet", "unheld+quiet", "alone")
PAIRS = {
    "add: alike-all": ("alike_add", "all_add"),
    "add: none-all": ("none_add", "all_add"),
    "few: alike-all": ("alike_few", "all_few"),
    "all: add-few": ("all_add", "all_few"),
    "alike: add-few": ("alike_add", "alike_few"),
}


def build(seed: int, arm: str, ms: int, topology: int) -> Akin:
    narrow, prove = exp6.ARMS["proven"]
    return Akin(seed, *ALIKE, narrow, Gather(), Second(), prove, ARMS[arm], RULE, ms, topology)


def cut(life: Any, what: str) -> Any:
    """A copy of the field as it is now, with this cut."""
    g = clone(life.g)
    firsts = {str(i) for i in range(FIRST)}
    mine = [u for u, x in life.at.items() if x.label in firsts]
    others = [u for u in life.at if u not in mine]

    def free(unit: int, source: int) -> None:
        lib().sim_enter(g.ptr, int(unit), int(source), ct.c_double(0.0))

    for u in others:
        if what == "alone":
            g.death(u)
        if "unheld" in what:
            for x in mine:
                free(x, u)
        if "quiet" in what:
            for x in life.at[u].target:
                free(x, u)
    return g


def after(life: Any, seed: int) -> dict[str, list[list[int]]]:
    """For each cut: of each small change of each of the first four, who came how often."""
    rng = np.random.default_rng([seed, 51])
    cues, rests, _ = world(rng)
    asks = [[alter(k, c, rng) for k in KINDS] for c in cues]
    touches = [x for i in range(FIRST) for x, k in zip(asks[i], KINDS, strict=True) if k in SMALL]
    return {
        what: came(SimpleNamespace(g=cut(life, what)), touches, rests, TRIES, seed + 2 * 10**6)[
            0
        ].tolist()
        for what in CUTS
    }


def job(args: tuple[int, str, int, str]) -> dict[str, Any]:
    lives: list[Akin] = []

    def kept(*a: Any) -> Akin:
        lives.append(build(*a))
        return lives[-1]

    r = exp7.job(args, kept)
    return r | ({"cut": after(lives[0], args[0])} if r["part"] == "add" else {})


def measure(r: dict[str, Any]) -> dict[str, float]:
    q = exp7.measure(r) | {"held": r["held"]}
    for what, hits in r.get("cut", {}).items():
        own = [h[n // len(SMALL)] for n, h in enumerate(hits)]
        four = [sum(h[:FIRST]) for h in hits]
        q[f"cut_{what}"] = float(np.mean(own)) / TRIES
        q[f"cut_wrong_{what}"] = float(np.mean(np.subtract(four, own))) / TRIES / (FIRST - 1)
        q[f"cut_others_{what}"] = float(np.mean([sum(h[FIRST:]) for h in hits])) / TRIES
    return q


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Means over wirings: each arm and life, then the differences the plan names."""
    cell: dict[str, dict[int, list[dict[str, float]]]] = {}
    for r in rows:
        name = f"{r['arm']}_{r['part']}"
        cell.setdefault(name, {}).setdefault(r["topology"], []).append(measure(r))
    mean = {
        a: {k: np.array([np.mean([q[k] for q in w[t]]) for t in sorted(w)]) for k in w[min(w)][0]}
        for a, w in cell.items()
    }
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        s[a]["max_hz_ever"] = max(q["max_hz"] for lives in w.values() for q in lives)
    for name, (x, y) in PAIRS.items():
        s[name] = {k: boot(mean[x][k] - mean[y][k]) for k in mean[x] if k in mean[y]}
    for a in ARMS:
        q = mean[f"{a}_add"]
        s[f"{a}: cut"] = {
            f"{kind}{what}": boot(q[f"{kind}{what}"] - q[f"{kind}as_is"])
            for kind in ("cut_", "cut_wrong_", "cut_others_") for what in CUTS[1:]
        }  # fmt: skip
    return json.loads(json.dumps(s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5200, 5248], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=501, help="the first of the sixteen")
    p.add_argument("--part", choices=("all",), default="all")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    if a.check:
        if summed(load(a.out)) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    seeds = list(range(*a.seeds))
    todo = [(s, arm, a.wirings + s % WIRINGS, part) for s in seeds for part, arm in CELLS]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:  # one seed to a worker: its lives share the noise drawn for it
        rows = pool.map(job, todo, chunksize=len(CELLS))
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = summed(rows)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    narrow, prove = exp6.ARMS["proven"]
    config = {
        "part": a.part,
        "cells": [list(x) for x in CELLS],
        "arms": {x: vars(k) for x, k in ARMS.items()},
        "narrow": vars(narrow),
        "prove": vars(prove),
        "cuts": list(CUTS),
        "wirings": sorted({t for _, _, t, _ in todo}),
    }
    write_result("exp8.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
