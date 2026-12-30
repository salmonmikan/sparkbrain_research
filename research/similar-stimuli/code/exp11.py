"""Experiment 11: is a stimulus that comes rarely swallowed by a like one that comes often?

    python research/similar-stimuli/code/exp11.py --out OUT --seeds 5800 5848 --wirings 621
    python research/similar-stimuli/code/exp11.py --out OUT --check     # recompute from raw

Four stimuli for 30 minutes. Two come seven times as often as the other two. Two of three
places of a cue may be those of its twin, as in exp10.py. The lives differ in whose twin it is:

none:  no twins.
often: the twin of each rare stimulus is one that comes often.
rare:  the two rare ones are twins, and so are the two that come often.

The timetable is the same in all three, and so are the cues of ``often`` and ``rare``.

cap: narrows, as chosen in experiment 9. open: never narrows. shift: like cap, but a unit that
was wrong while another was right moves weight to the entries it did not use (contest.py).
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp8.py, on the path
import exp9
import exp10

# isort: split
import numpy as np
from contest import Contest, Contesting
from exp1 import ALONE_MS, GAP_MS, RULE, TRIES, UNITS, VARIED, boot, load, write_result
from exp3 import ALIKE
from exp5 import FIRST, KINDS, SLOTS, WIRINGS
from exp10 import SURE, nearest
from gather import Gather
from near import Places, Touch, alter, came
from second import Second

MATES = ("none", "often", "rare")
OFTEN, RARE = (0, 1), (2, 3)  # which come often, and which rarely
TIMES = 7  # so many times as often
ROUND = 2 * TIMES + 2
AT = (SLOTS // 4, SLOTS // 2, 3 * SLOTS // 4, SLOTS)  # asked after so many comings of any
LATE = AT[2:]
ARMS = ("cap", "open", "shift")
# "second", and no twins with "open" and "shift", were tried before the plan, and are in no block
CELLS = (("none", "cap"), *((x, a) for x in ("often", "rare") for a in ARMS))
PAIRS = {
    **{f"{a}: often-rare": (f"{a}_often", f"{a}_rare") for a in ARMS},
    "cap: often-none": ("cap_often", "cap_none"),
    **{f"{x}: cap-open": (f"cap_{x}", f"open_{x}") for x in ("often", "rare")},
    **{f"{x}: shift-cap": (f"shift_{x}", f"cap_{x}") for x in ("often", "rare")},
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Any:
    if arm != "shift":
        return exp9.build(seed, arm, total_ms, topology)
    narrow, prove = exp9.ARMS["cap"]
    parts = (*ALIKE, narrow, Gather(), Second(), prove, RULE, total_ms, topology)
    return Contesting(seed, *parts, contest=Contest())


def world(mates: str, seed: int) -> tuple[list[Places], list[Places]]:
    """Cues and what follows; 0 and 1 will come often, 2 and 3 rarely."""
    rng = np.random.default_rng([seed, 111, mates == "none"])
    cues, rests = exp10.world("far" if mates == "none" else "pairs", rng)
    who = [0, 2, 1, 3] if mates == "often" else [0, 1, 2, 3]  # twins are 0, 1 and 2, 3
    return [cues[i] for i in who], [rests[i] for i in who]


def timetable(seed: int) -> list[int]:
    """In each round of sixteen, the often ones seven times each and the rare ones once."""
    rng = np.random.default_rng([seed, 91])
    one = np.array([i for i in OFTEN for _ in range(TIMES)] + list(RARE))
    return [int(i) for _ in range(SLOTS // ROUND) for i in rng.permutation(one)]


def reader(cues: list[Places], asks: list[tuple[int, Touch]], draws: int = 1200) -> list[float]:
    """As in exp10.py, for one who also knows how often each comes."""
    rng = np.random.default_rng(0)
    seen = [Counter(alter(str(rng.choice(VARIED)), c, rng) for _ in range(draws)) for c in cues]
    often = [TIMES if i in OFTEN else 1 for i in range(FIRST)]
    of = [
        (seen[i][x] * often[i], sum(s[x] * n for s, n in zip(seen, often, strict=True)))
        for i, x in asks
    ]
    return [round(a / b, 3) if b else 1.0 for a, b in of]


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    seed, arm, topology, mates = args
    cues, rests = world(mates, seed)
    rng = np.random.default_rng([seed, 112])
    names = list(itertools.product(range(FIRST), KINDS))
    asks = [alter(k, cues[i], rng) for i, k in names]
    sure = reader(cues, [(i, x) for (i, _), x in zip(names, asks, strict=True)])
    order = timetable(seed)
    own = [np.random.default_rng([seed, 72, i]) for i in range(FIRST)]
    life = build(seed, arm, ALONE_MS + SLOTS * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    asked: list[Any] = []
    for slot in range(SLOTS + 1):
        if slot in AT:
            hits = came(life, asks, rests, TRIES, seed + 10**6)[0].tolist()
            asked += [[slot, i, k, h] for (i, k), h in zip(names, hits, strict=True)]
        if slot == SLOTS:
            break
        i = order[slot]
        life.give(alter(str(own[i].choice(VARIED)), cues[i], own[i]), rests[i], str(i))
        life.run(GAP_MS)
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    return {
        "seed": seed, "arm": arm, "topology": topology, "varied": True, "mates": mates,
        "cues": cues, "rests": rests, "sure": sure, "asked": asked, "alive": life.alive,
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
        "verdicts": life.verdicts, "kept": exp10.kept(life, cues),
        "moved": getattr(life, "moved", 0),
    }  # fmt: skip


def measure(r: dict[str, Any]) -> dict[str, float]:
    """One life, as shares of tries, for the rare and the often ones apart. right: what follows
    the stimulus came. near: what follows its twin did (without twins: another, on average).
    gap: right - near. swallowed: what follows the twin came more often than the right one.
    clean: asked unaltered; sure: altered a little, but one could tell whose it was."""
    q: dict[str, float] = {}
    sure = dict(zip(itertools.product(range(FIRST), KINDS), r["sure"], strict=True))
    for who, group in (("rare", RARE), ("often", OFTEN)):
        for at in AT:
            got = [(i, k, h) for a, i, k, h in r["asked"] if a == at and i in group]
            for name, mine in (
                ("clean", [(i, h) for i, k, h in got if k == "clean"]),
                ("sure", [(i, h) for i, k, h in got if k != "clean" and sure[i, k] > SURE]),
                ("small", [(i, h) for i, k, h in got if k != "clean"]),
            ):
                right = np.array([h[i] for i, h in mine]) / TRIES
                near = np.array([np.mean([h[j] for j in nearest(r["cues"], i)]) for i, h in mine])
                near = near / TRIES
                q[f"{who}_{name}_right_{at}"] = float(right.mean())
                q[f"{who}_{name}_near_{at}"] = float(near.mean())
                q[f"{who}_{name}_gap_{at}"] = float((right - near).mean())
                q[f"{who}_{name}_swallowed_{at}"] = float((near > right).mean())
        mine = [k for k in r["kept"] if k[0] in group]
        q[f"{who}_alive"] = float(len(mine))
        for n, places in ((1, "shared"), (2, "alone")):
            left = [k[n] for k in mine if k[n] is not None]
            if left:
                q[f"{who}_kept_{places}"] = float(np.mean(left))
        q[f"{who}_share_sure"] = float(
            np.mean([s > SURE for (i, k), s in sure.items() if k != "clean" and i in group])
        )
    for k in {x.rsplit("_", 1)[0] for x in q if x.endswith(f"_{SLOTS}")}:
        q[f"{k}_late"] = float(np.mean([q[f"{k}_{at}"] for at in LATE]))
    q["behind"] = q["rare_clean_near_late"] - q["often_clean_near_late"]
    q["moved"] = float(r["moved"])
    q["alive_end"], q["births"] = float(np.mean(r["alive"][-60:])), float(len(r["births"]))
    q["hz"], q["max_hz"] = r["hz"]
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    return dict(sorted(q.items()))


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Means over wirings: each arm and level, then the differences the plan names."""
    cell: dict[str, dict[int, list[dict[str, float]]]] = {}
    for r in rows:
        name = f"{r['arm']}_{r['mates']}"
        cell.setdefault(name, {}).setdefault(r["topology"], []).append(measure(r))
    mean: dict[str, dict[str, Any]] = {}
    for a, w in cell.items():  # what is left of entries: of the lives that have such a unit
        every = sorted({k for lives in w.values() for q in lives for k in q})
        some = {k: [[q[k] for q in w[t] if k in q] for t in sorted(w)] for k in every}
        mean[a] = {k: np.array([np.mean(v) for v in x]) for k, x in some.items() if all(x)}
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        s[a]["max_hz_ever"] = max(q["max_hz"] for lives in w.values() for q in lives)
    for name, (x, y) in PAIRS.items():
        if x in mean and y in mean:
            s[name] = {k: boot(mean[x][k] - mean[y][k]) for k in mean[x] if k in mean[y]}
    return json.loads(json.dumps(s))


def configured(part: str, todo: list[tuple[Any, ...]]) -> dict[str, Any]:
    like = {x: exp9.ARMS["cap" if x == "shift" else x] for x in ARMS}
    arms: dict[str, Any] = {
        x: {"narrow": vars(narrow), "prove": vars(prove)} for x, (narrow, prove) in like.items()
    }
    arms["shift"]["contest"] = vars(Contest())
    return {
        "part": part,
        "cells": [list(x) for x in CELLS],
        "arms": arms,
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"slots": SLOTS, "times": TIMES, "at": AT, "late": LATE, "sure": SURE},
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5800, 5848], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=621, help="the first of the sixteen")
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
    todo = [(s, arm, a.wirings + s % WIRINGS, mates) for s in seeds for mates, arm in CELLS]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:  # one seed to a worker: its lives share the noise drawn for it
        rows = pool.map(job, todo, chunksize=len(CELLS))
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = summed(rows)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    write_result("exp11.py", a, seeds, configured(a.part, todo), summary)


if __name__ == "__main__":
    main()
