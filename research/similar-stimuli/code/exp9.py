"""Experiment 9: halfway through a life, something else follows two of the four stimuli. Does a
born unit that is spared for its record (proven.py) let go of what no longer holds?

    python research/similar-stimuli/code/exp9.py --out OUT --seeds 5400 5448 --wirings 541
    python research/similar-stimuli/code/exp9.py --out OUT --check     # recompute from raw

turn: the lives of exp5.py's few, 30 minutes with four stimuli. From TURN on, what follows
      stimuli 0 and 1 is new; 2 and 3 stay as they were.
fresh: the same, but 0 and 1 do not come before TURN: how fast is the new learned without an old?
swap: that of exp6.py: a stimulus that no longer comes should still be remembered longer.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp8.py, on the path
import exp7

# isort: split
import exp6

# isort: split
import numpy as np
from exp1 import ALONE_MS, GAP_MS, RULE, SMALL, TRIES, UNITS, VARIED, boot, load, write_result
from exp3 import ALIKE
from exp5 import FIRST, KINDS, SLOTS, WIRINGS, world
from gather import Gather
from near import PLACES, Places, alter, came, on_or_next
from proven import Prove, Proving
from second import Second

TURN = SLOTS // 2  # in comings; by then each has come 180 times
CHANGED = (0, 1)
AT = (0, 4, 12, 24, 48, 96, 180)  # asked after so many comings of each since TURN
EARLY, LATE = (4, 12, 24), (48, 96, 180)
CHOSEN = exp6.CHOSEN
ARMS = {
    "proven": exp6.ARMS["proven"],  # experiments 6 to 8
    "second": exp6.ARMS["second"],  # nobody is spared: experiments 4 and 5
    "cap": (CHOSEN, Prove(most=20.0)),  # the record counts for 20 at most
    # tried before the plan was fixed, and in no block
    "cap10": (CHOSEN, Prove(most=10.0)),
    "own": (CHOSEN, Prove(spare="alike")),  # not spared if its whole own cue made it fire
}

CELLS = (
    ("turn", "proven"),
    ("turn", "second"),
    ("turn", "cap"),
    ("fresh", "proven"),
    ("swap", "proven"),
    ("swap", "second"),
    ("swap", "cap"),
)
PAIRS = {
    "turn: proven-second": ("proven_turn", "second_turn"),
    "turn: cap-proven": ("cap_turn", "proven_turn"),
    "turn: cap-second": ("cap_turn", "second_turn"),
    "proven: turn-fresh": ("proven_turn", "proven_fresh"),
    "swap: proven-second": ("proven_swap", "second_swap"),
    "swap: cap-proven": ("cap_swap", "proven_swap"),
    "swap: cap-second": ("cap_swap", "second_swap"),
}  # fmt: skip


def build(seed: int, arm: str, total_ms: int, topology: int) -> Proving:
    narrow, prove = ARMS[arm]
    return Proving(seed, *ALIKE, narrow, Gather(), Second(), prove, RULE, total_ms, topology)


def other_rests(cues: list[Places], rests: list[Places], rng: np.random.Generator) -> list[Places]:
    """What follows the changed stimuli from TURN on, as unlike everything as world() has it."""
    every = list(itertools.combinations(range(PLACES), 3))
    order = [every[i] for i in rng.permutation(len(every))]
    got: list[Places] = []
    # one shared place at most, as in world(); if there is no such rest, fewer things to be unlike
    for i in CHANGED:
        for others in ([*cues, *rests, *got], [cues[i], *rests, *got]):
            fits = [
                r for r in order
                if on_or_next(r, cues[i]) == 0 and all(len(set(r) & set(x)) <= 1 for x in others)
            ]  # fmt: skip
            if fits:
                got.append(fits[0])
                break
        else:
            raise ValueError("nothing left to follow")
    return got


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    seed, arm, topology, part = args
    if part == "swap":
        return exp6.exp5.job(args, build)
    rng = np.random.default_rng([seed, 51])
    cues, rests, _ = world(rng)
    cues, rests = cues[:FIRST], rests[:FIRST]
    asks = [alter(k, c, rng) for c in cues for k in KINDS]
    new = other_rests(cues, rests, np.random.default_rng([seed, 90]))
    after = [*new, *rests[len(new) :]]
    # how a stimulus comes the n-th time is the same in every life of this seed
    own = [np.random.default_rng([seed, 72, i]) for i in range(FIRST)]
    given = [[alter(str(r.choice(VARIED)), c, r) for _ in range(SLOTS // FIRST)]
             for r, c in zip(own, cues, strict=True)]  # fmt: skip
    turns = np.random.default_rng([seed, 91])
    order = [int(i) for _ in range(SLOTS // FIRST) for i in turns.permutation(FIRST)]
    life = build(seed, arm, ALONE_MS + SLOTS * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    asked: list[Any] = []
    times = [0] * FIRST
    for slot in range(SLOTS + 1):
        since = (slot - TURN) / FIRST
        if since in AT:
            hits = came(life, asks, [*rests, *new], TRIES, seed + 10**6)[0].tolist()
            names = itertools.product(range(FIRST), KINDS)
            asked += [[int(since), i, k, h] for (i, k), h in zip(names, hits, strict=True)]
        if slot == SLOTS:
            break
        i = order[slot]
        if part == "fresh" and slot < TURN and i in CHANGED:
            life.run(exp7.STEP)
        else:
            turned = slot >= TURN and i in CHANGED
            life.give(given[i][times[i]], after[i] if turned else rests[i], f"{i}{'n' * turned}")
        times[i] += 1
        life.run(GAP_MS)
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    units = [(x.label, life.g.entries[x.unit]) for x in life.at.values()]
    return {
        "seed": seed, "arm": arm, "topology": topology, "varied": True, "part": part,
        "cues": cues, "rests": [*rests, *new], "asked": asked, "alive": life.alive,
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        # of each born unit alive at the end: whose, how much is left of its entries, its record
        "left": [[x, round(float(e.now.sum() / e.born.sum()), 4), e.right, e.wrong]
                 for x, e in units],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
        "verdicts": life.verdicts, "whole": life.whole,
    } | life.more()  # fmt: skip


def measure(r: dict[str, Any]) -> dict[str, float]:
    """One life, as shares of tries, over the four small changes. new, old: what follows the
    changed stimuli now, and what did before. same: the two others. wrong: what follows another."""
    if r["part"] == "swap":
        return exp6.measure(r)
    q: dict[str, float] = {}
    for at in AT:
        got = {(i, k): h for a, i, k, h in r["asked"] if a == at}
        turned = [(i, got[i, k]) for i in CHANGED for k in SMALL]
        same = [(i, got[i, k]) for i in range(len(CHANGED), FIRST) for k in SMALL]
        q[f"new_{at}"] = float(np.mean([h[FIRST + i] for i, h in turned])) / TRIES
        q[f"old_{at}"] = float(np.mean([h[i] for i, h in turned])) / TRIES
        q[f"same_{at}"] = float(np.mean([h[i] for i, h in same])) / TRIES
        wrong = [sum(h) - h[i] - (h[FIRST + i] if i in CHANGED else 0) for i, h in turned + same]
        q[f"wrong_{at}"] = float(np.mean(wrong)) / TRIES
        q[f"right_{at}"] = q[f"new_{at}"] - q[f"old_{at}"]
    for name, when in (("early", EARLY), ("late", LATE)):
        for k in ("new", "old", "same", "wrong", "right"):
            q[f"{k}_{name}"] = float(np.mean([q[f"{k}_{at}"] for at in when]))
    q["alive_end"], q["alive_most"] = float(np.mean(r["alive"][-60:])), float(max(r["alive"]))
    q["births"], (q["hz"], q["max_hz"]) = float(len(r["births"])), r["hz"]
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    q["whole"], q["taken"] = float(r["whole"]), r["taken"]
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
    return json.loads(json.dumps(s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5400, 5448], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=541, help="the first of the sixteen")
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
    config = {
        "part": a.part,
        "cells": [list(x) for x in CELLS],
        "arms": {
            x: {"narrow": vars(ARMS[x][0]), "prove": vars(ARMS[x][1])}
            for x in ("proven", "second", "cap")
        },
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"first": FIRST, "slots": SLOTS, "turn": TURN, "changed": CHANGED, "at": AT},
    }
    write_result("exp9.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
