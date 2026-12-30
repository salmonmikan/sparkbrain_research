"""Experiment 10: how much alike may stimuli be before the field mixes them up?

    python research/similar-stimuli/code/exp10.py --out OUT --seeds 5600 5648 --wirings 581
    python research/similar-stimuli/code/exp10.py --out OUT --check     # recompute from raw

Four stimuli for 30 minutes, coming altered as in exp1.py. The lives differ in how close the
cues are to each other:

far:   at most one place of one lies on or next to another's.
one:   all four share one place.
pairs: two pairs of twins. Twins share two of their three places; the third is not near.
all:   all four are twins of each other: they share the same two places.

Some altered comings could have been of either twin (without the one place in which they differ).
``reader`` says how sure one could be who knew exactly how cues come altered.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from collections import Counter
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp8.py, on the path
import exp9

# isort: split
import numpy as np
from exp1 import ALONE_MS, GAP_MS, TRIES, UNITS, VARIED, boot, load, write_result
from exp5 import FIRST, KINDS, SLOTS, WIRINGS, apart
from near import PLACES, Places, Touch, alter, came, different, on_or_next
from proven import Prove

LEVELS = ("far", "one", "pairs", "all")
AT = (12, 48, 180, 360)  # asked after so many comings of each
LATE = (180, 360)
SURE = 0.9
EVERY = list(itertools.combinations(range(PLACES), 3))
WIDE = [c for c in EVERY if c[2] - c[0] < PLACES - 1]  # can slide at least one way
exp9.ARMS["open"] = (replace(exp9.CHOSEN, down=0.0), Prove(most=20.0))  # never narrows
ARMS = ("cap", "open")
CELLS = tuple((x, a) for x in LEVELS for a in ARMS)
PAIRS = {
    **{f"{x}: cap-open": (f"cap_{x}", f"open_{x}") for x in LEVELS},
    **{f"cap: {x}-far": (f"cap_{x}", "cap_far") for x in LEVELS[1:]},
    "cap: pairs-all": ("cap_pairs", "cap_all"),
    "open: all-far": ("open_all", "open_far"),
}


def twins(x: Places, y: Places) -> bool:
    """Two of three places the same; the third neither on nor next to any of the other."""
    return len(set(x) & set(y)) == 2 and on_or_next(x, y) == 2 and on_or_next(y, x) == 2


def fits(level: str, c: Places, cues: list[Places]) -> bool:
    """May this be the next cue after these?"""
    n = len(cues)
    if level == "pairs":
        return all(twins(c, x) if j // 2 == n // 2 else different(c, x) for j, x in enumerate(cues))
    if level == "far":
        return all(different(c, x) for x in cues)
    same = set(c).intersection(*cues)
    if level == "one":
        return len(same or c) >= 1 and all(
            len(set(c) & set(x)) == 1 and apart(c, x) and len(same) == 1 for x in cues
        )
    return all(twins(c, x) and len(same) == 2 for x in cues)


def world(level: str, rng: np.random.Generator) -> tuple[list[Places], list[Places]]:
    """Four cues this close to each other, and what follows each."""
    while True:
        cues: list[Places] = []
        while len(cues) < FIRST:
            good = [c for c in WIDE if fits(level, c, cues)]
            if not good:
                break
            cues.append(good[int(rng.integers(len(good)))])
        rests: list[Places] = []
        for i in rng.permutation(len(EVERY)):
            r = EVERY[i]
            if (
                len(rests) < len(cues)
                and on_or_next(r, cues[len(rests)]) == 0
                and all(len(set(r) & set(x)) <= 1 for x in rests + cues)
            ):
                rests.append(r)
        if len(rests) == FIRST:
            return cues, rests


def reader(cues: list[Places], asks: list[tuple[int, Touch]], draws: int = 1200) -> list[float]:
    """For each (whose, coming): how sure could one be whose it was, all being as frequent?"""
    rng = np.random.default_rng(0)
    seen = [Counter(alter(str(rng.choice(VARIED)), c, rng) for _ in range(draws)) for c in cues]
    of = [(seen[i][x], sum(s[x] for s in seen)) for i, x in asks]
    return [round(a / b, 3) if b else 1.0 for a, b in of]


def nearest(cues: list[Any], i: int) -> list[int]:
    """The twins of a cue; if it has none, all others."""
    others = [j for j in range(len(cues)) if j != i]
    return [j for j in others if twins(tuple(cues[i]), tuple(cues[j]))] or others


def kept(life: Any, cues: list[Places]) -> list[list[Any]]:
    """For each living unit: whose, how much of their first weight its entries still have from
    the places its cue shares with the nearest others and from those it has alone, and how
    often it was right and wrong."""
    got: list[list[Any]] = []
    place = {int(u): p for p, u in enumerate(life.row)}
    for unit, spark in life.at.items():
        i, e = int(spark.label), life.g.entries[unit]
        taken = {p for j in nearest(cues, i) for p in cues[j]}
        left: dict[bool, list[float]] = {True: [], False: []}
        for u, now, born in zip(e.source.tolist(), e.now, e.born, strict=True):
            if place[u] in cues[i]:
                left[place[u] in taken].append(float(now / born))
        both = [round(float(np.mean(left[k])), 3) if left[k] else None for k in (True, False)]
        got.append([i, *both, e.right, e.wrong])
    return got


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    seed, arm, topology, level = args
    rng = np.random.default_rng([seed, 101, LEVELS.index(level)])
    cues, rests = world(level, rng)
    names = list(itertools.product(range(FIRST), KINDS))
    asks = [alter(k, cues[i], rng) for i, k in names]
    sure = reader(cues, [(i, x) for (i, _), x in zip(names, asks, strict=True)])
    own = [np.random.default_rng([seed, 72, i]) for i in range(FIRST)]
    given = [[alter(str(r.choice(VARIED)), c, r) for _ in range(SLOTS // FIRST)]
             for r, c in zip(own, cues, strict=True)]  # fmt: skip
    turns = np.random.default_rng([seed, 91])
    order = [int(i) for _ in range(SLOTS // FIRST) for i in turns.permutation(FIRST)]
    life = exp9.build(seed, arm, ALONE_MS + SLOTS * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    asked: list[Any] = []
    times = [0] * FIRST
    for slot in range(SLOTS + 1):
        if slot / FIRST in AT:
            hits = came(life, asks, rests, TRIES, seed + 10**6)[0].tolist()
            asked += [[slot // FIRST, i, k, h] for (i, k), h in zip(names, hits, strict=True)]
        if slot == SLOTS:
            break
        i = order[slot]
        life.give(given[i][times[i]], rests[i], str(i))
        times[i] += 1
        life.run(GAP_MS)
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    return {
        "seed": seed, "arm": arm, "topology": topology, "varied": True, "level": level,
        "cues": cues, "rests": rests, "sure": sure, "asked": asked, "alive": life.alive,
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
        "verdicts": life.verdicts, "kept": kept(life, cues),
    }  # fmt: skip


def measure(r: dict[str, Any]) -> dict[str, float]:
    """One life, as shares of tries. right: what follows the stimulus came. wrong: what follows
    another, for one other on average. near: the same for one of its twins, if it has any. gap:
    right - near. mixed: at least as often as the right one, what follows some other came.
    clean: asked unaltered; sure: altered a little, but so that it could have been no other.
    kept_shared, kept_alone: what is left of a living unit's entries (see ``kept``);
    leans_alone: the part of it that comes from places of its own, 0.5 when nothing was lost.
    Only units with both kinds count for these."""
    q: dict[str, float] = {}
    names = list(itertools.product(range(FIRST), KINDS))
    sure = dict(zip(names, r["sure"], strict=True))
    for at in AT:
        got = [(i, k, h) for a, i, k, h in r["asked"] if a == at]
        for name, mine in (
            ("clean", [(i, h) for i, k, h in got if k == "clean"]),
            ("sure", [(i, h) for i, k, h in got if k != "clean" and sure[i, k] > SURE]),
            ("small", [(i, h) for i, k, h in got if k != "clean"]),
        ):
            right = float(np.mean([h[i] for i, h in mine])) / TRIES
            wrong = float(np.mean([(sum(h) - h[i]) / (FIRST - 1) for i, h in mine])) / TRIES
            q[f"{name}_right_{at}"], q[f"{name}_wrong_{at}"] = right, wrong
            q[f"{name}_apart_{at}"] = right - wrong
            alike = [[h[j] for j in nearest(r["cues"], i)] for i, h in mine]
            q[f"{name}_near_{at}"] = float(np.mean([np.mean(x) for x in alike])) / TRIES
            q[f"{name}_gap_{at}"] = right - q[f"{name}_near_{at}"]
            others = [max(x for j, x in enumerate(h) if j != i) >= h[i] for i, h in mine]
            q[f"{name}_mixed_{at}"] = float(np.mean(others))
    for k in {x.rsplit("_", 1)[0] for x in q}:
        q[f"{k}_late"] = float(np.mean([q[f"{k}_{at}"] for at in LATE]))
    q["share_sure"] = float(np.mean([s > SURE for (_, k), s in sure.items() if k != "clean"]))
    if r["level"] != "far":  # there, most share no place
        # a unit born of an altered coming may have no entry of one of the two kinds
        ways = [(x[1], x[2]) for x in r["kept"] if None not in x[1:3]]
        q["kept_shared"], q["kept_alone"] = (float(np.mean(x)) for x in zip(*ways, strict=True))
        q["leans_alone"] = float(np.mean([y / (x + y) if x + y else 0.5 for x, y in ways]))
    q["alive_end"], q["births"] = float(np.mean(r["alive"][-60:])), float(len(r["births"]))
    q["hz"], q["max_hz"] = r["hz"]
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    return dict(sorted(q.items()))


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Means over wirings: each arm and level, then the differences the plan names."""
    cell: dict[str, dict[int, list[dict[str, float]]]] = {}
    for r in rows:
        name = f"{r['arm']}_{r['level']}"
        cell.setdefault(name, {}).setdefault(r["topology"], []).append(measure(r))
    mean = {
        a: {k: np.array([np.mean([q[k] for q in w[t]]) for t in sorted(w)]) for k in w[min(w)][0]}
        for a, w in cell.items()
    }
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        s[a]["max_hz_ever"] = max(q["max_hz"] for lives in w.values() for q in lives)
    for name, (x, y) in PAIRS.items():
        if x in mean and y in mean:
            s[name] = {k: boot(mean[x][k] - mean[y][k]) for k in mean[x] if k in mean[y]}
    return json.loads(json.dumps(s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5600, 5648], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=581, help="the first of the sixteen")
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
    todo = [(s, arm, a.wirings + s % WIRINGS, level) for s in seeds for level, arm in CELLS]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:  # one seed to a worker: its lives share the noise drawn for it
        rows = pool.map(job, todo, chunksize=len(CELLS))
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = summed(rows)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    config = {
        "part": a.part,
        "cells": [list(x) for x in CELLS],
        "arms": {
            x: {"narrow": vars(exp9.ARMS[x][0]), "prove": vars(exp9.ARMS[x][1])} for x in ARMS
        },
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"first": FIRST, "slots": SLOTS, "at": AT, "late": LATE, "sure": SURE},
    }
    write_result("exp10.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
