"""Experiment 5: new stimuli keep arriving. Are they learned, are the earlier ones kept, and does
the number of born units still stop?

    python research/similar-stimuli/code/exp5.py --out OUT --seeds 4600 4648 --wirings 381
    python research/similar-stimuli/code/exp5.py --out OUT --check     # recompute from raw

Four stimuli from the start, then a new one every 2.5 minutes until there have been twelve;
30 minutes in all. add: all of them go on coming. swap: with each arrival the oldest stops, so
four are coming at any time. few: only the first four, all the time.
How a coming is altered, and what counts as recalled, are those of exp1.py.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
import json
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py, an exp3.py and an exp4.py, on the path
import exp4

# isort: split
import grow
import numpy as np
from exp1 import ALONE_MS, GAP_MS, SMALL, TRIES, UNITS, VARIED, boot, load, write_result
from near import PLACES, Places, Touch, alter, came, clean, on_or_next

WIRINGS = 16  # per block; eight in the experiments before this one
FIRST, ALL = 4, 12
START, EVERY, SLOTS = 192, 120, 1440  # in comings, of 1.24 s
YOUNG = 12  # a stimulus is first asked after this many comings
KINDS = ("clean", *SMALL)
PARTS = {
    "add": ("second", "gather", "narrow", "never"),
    "swap": ("second", "gather", "narrow"),
    "few": ("second", "gather"),
}


# Asking draws many short noises, which push a life's own out of grow.py's cache. Kept here, the
# lives of one seed share it. The numbers are the same.
drawn = grow.kicks
for_life = lru_cache(maxsize=1)(drawn.__wrapped__)


def kicks(noise_seed: int, n: int, prob: float, total_ms: int) -> Any:
    return (for_life if total_ms > 10**5 else drawn)(noise_seed, n, prob, total_ms)


grow.kicks = kicks


def apart(x: Places, y: Places) -> bool:
    """Not the same stimulus: one shared place at most, and never all three on or next to it."""
    return len(set(x) & set(y)) <= 1 and max(on_or_next(x, y), on_or_next(y, x)) <= 2


def world(rng: np.random.Generator) -> tuple[list[Places], list[Places], list[Places]]:
    """Twelve cues, what follows each, and up to four cues that never come."""
    every = list(itertools.combinations(range(PLACES), 3))
    wide = [c for c in every if c[2] - c[0] < PLACES - 1]  # can slide at least one way
    while True:
        cues: list[Places] = []
        for i in rng.permutation(len(wide)):
            if all(apart(wide[i], c) for c in cues):
                cues.append(wide[i])
        cues, foils = cues[:ALL], cues[ALL : ALL + 4]
        rests: list[Places] = []
        for i in rng.permutation(len(every)):
            r = every[i]
            if (
                len(rests) < len(cues)
                and on_or_next(r, cues[len(rests)]) == 0
                and all(len(set(r) & set(x)) <= 1 for x in rests + cues)
            ):
                rests.append(r)
        if len(rests) == ALL and foils:
            return cues, rests, foils


def coming(part: str, slot: int) -> list[int]:
    """Which stimuli are coming at this time of life?"""
    late = 0 if part == "few" else min(ALL - FIRST, max(0, (slot - START) // EVERY + 1))
    return list(range(late if part == "swap" else 0, FIRST + late))


def timetable(part: str, rng: np.random.Generator) -> list[int]:
    """Which comes in each slot: all that are coming in a random order, then again."""
    order: list[int] = []
    round_: list[int] = []
    for slot in range(SLOTS):
        now = coming(part, slot)
        round_ = [i for i in round_ if i in now]
        if not round_ or max(now) > max(order, default=-1) and max(now) not in round_:
            round_ = [int(i) for i in rng.permutation(now)]
        order.append(round_.pop())
    return order


def job(args: tuple[Any, ...], build: Any = None) -> dict[str, Any]:
    seed, arm, topology, part = args
    rng = np.random.default_rng([seed, 51])
    cues, rests, foils = world(rng)
    asks = [[alter(k, c, rng) for k in KINDS] for c in cues]
    # the same stimuli, first asked the same way, whatever the part
    own = np.random.default_rng([seed, 52, list(PARTS).index(part)])
    order = timetable(part, own)
    how = [str(own.choice(VARIED)) for _ in order]
    given = [alter(k, cues[i], own) for k, i in zip(how, order, strict=True)]
    life = (build or exp4.build)(seed, arm, ALONE_MS + SLOTS * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    asked: list[Any] = []

    def ask(slot: int, who: list[int], when: str) -> None:
        touches = [x for i in who for x in asks[i]]
        if when == "end":
            touches += [clean(x) for x in foils] + [Touch((), ())]
        hits = came(life, touches, rests, TRIES, seed + 10**6)[0].tolist()
        names = [(i, k) for i in who for k in KINDS]
        names += [(-1, "foil")] * len(foils) + [(-1, "none")]
        asked.extend([when, slot, i, k, h] for (i, k), h in zip(names, hits, strict=False))

    times = [0] * ALL
    for slot, (i, x) in enumerate(zip(order, given, strict=True)):
        if slot and coming(part, slot) != coming(part, slot - 1):
            ask(slot, list(range(max(coming(part, slot)) + 1)), "arrival")  # the new one too
        life.give(x, rests[i], str(i))
        life.run(GAP_MS)
        times[i] += 1
        if times[i] == YOUNG:
            ask(slot + 1, [i], "young")
    ask(SLOTS, list(range(ALL)), "end")
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    return {
        "seed": seed, "arm": arm, "topology": topology, "varied": True, "part": part,
        "cues": cues, "rests": rests, "times": times, "asked": asked, "alive": life.alive,
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
        "verdicts": life.verdicts, "seconds": getattr(life, "seconds", 0),
    } | getattr(life, "more", dict)()  # fmt: skip


def measure(r: dict[str, Any]) -> dict[str, float]:
    """One life, as shares of tries. ``small`` is exp1.py's: the four small changes."""
    by: dict[tuple[str, int, int], dict[str, list[int]]] = {}
    for when, slot, i, k, h in r["asked"]:
        by.setdefault((when, slot if when == "arrival" else 0, i), {})[k] = h
    q: dict[str, float] = {}

    def add(name: str, got: list[tuple[int, dict[str, list[int]]]]) -> None:
        if not got:
            return
        right = [[h[k][i] for k in SMALL] for i, h in got]
        wrong = [[sum(h[k]) - h[k][i] for k in SMALL] for i, h in got]
        q[f"small_{name}"] = float(np.mean(right)) / TRIES
        q[f"clean_{name}"] = float(np.mean([h["clean"][i] for i, h in got])) / TRIES
        q[f"wrong_{name}"] = float(np.mean(wrong)) / (ALL - 1) / TRIES

    here = coming(r["part"], SLOTS - 1)
    asked = {w: {i: h for (x, _, i), h in by.items() if x == w} for w in ("young", "end")}
    first, late = range(FIRST), range(FIRST, ALL)
    for when, got in asked.items():
        for name, who in (("first", first), ("late", late), ("coming", here)):
            add(f"{when}_{name}", [(i, got[i]) for i in who if i in got])
    add("end_gone", [(i, asked["end"][i]) for i in range(max(here)) if i not in here])
    slots = [START + n * EVERY for n in range(ALL - FIRST)] if r["part"] != "few" else []
    add("full_first", [(i, by["arrival", s, i]) for s in slots[:1] for i in first])
    add("before", [(FIRST + n, by["arrival", s, FIRST + n]) for n, s in enumerate(slots)])
    if r["part"] == "swap":  # the n-th to arrive takes the place of stimulus n
        for ago in range(1, len(slots)):
            got = [(n, by["arrival", slots[n + ago], n]) for n in range(len(slots) - ago)]
            add(f"gone_{ago}", got)
        labels = [int(x) for _, x, died in r["births"] if died is None]
        q["alive_gone"] = float(sum(i not in here for i in labels))
    if r["part"] != "few":
        q["late_less_first"] = q["small_young_late"] - q["small_young_first"]
        q["late_end_less_young"] = q["small_end_late"] - q["small_young_late"]
    foil = [h for _, _, i, k, h in r["asked"] if k == "foil"]
    q["foil"] = float(np.mean(foil)) / TRIES
    q["none"] = float(np.mean([h for *_, k, h in r["asked"] if k == "none"])) / TRIES
    q["alive_4min"] = float(np.mean(r["alive"][180:240]))
    q["alive_15min"] = float(np.mean(r["alive"][840:960]))
    q["alive_end"], q["alive_most"] = float(np.mean(r["alive"][-60:])), float(max(r["alive"]))
    q["alive_each"] = q["alive_end"] / len(here)
    q["births"], (q["hz"], q["max_hz"]) = float(len(r["births"])), r["hz"]
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    return q


def summed(
    rows: list[dict[str, Any]],
    parts: dict[str, tuple[str, ...]] = PARTS,
    measure: Any = measure,
) -> dict[str, Any]:
    """Means over wirings: each part and arm, then the differences the plan names."""
    cell: dict[str, dict[int, list[dict[str, float]]]] = {}
    for r in rows:
        cell.setdefault(f"{r['arm']}_{r['part']}", {}).setdefault(r["topology"], []).append(
            measure(r)
        )
    mean = {
        a: {k: np.array([np.mean([q[k] for q in w[t]]) for t in sorted(w)]) for k in w[min(w)][0]}
        for a, w in cell.items()
    }
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        for k in ("max_hz", "alive_most"):
            s[a][f"{k}_ever"] = max(q[k] for lives in w.values() for q in lives)
    same_part = [
        (f"{x}_{p}", f"{y}_{p}")
        for p, arms in parts.items()
        for x, y in itertools.combinations(arms, 2)
        if y != "never"
    ]
    same_arm = [(f"{x}_{p}", f"{x}_few") for p in ("add", "swap") for x in parts.get("few", ())]
    for x, y in same_part + same_arm:
        both = [k for k in mean[x] if k in mean[y]]
        s[f"{x}-{y}"] = {k: boot(mean[x][k] - mean[y][k]) for k in both}
    return json.loads(json.dumps(s))


def made(arm: str) -> dict[str, Any]:
    second = exp4.SECONDS.get(arm)
    (birth, fan), narrow, gather = exp4.exp3.ARMS["gather" if second else arm]
    how = {"birth": vars(birth), "fan": vars(fan), "narrow": vars(narrow)}
    return how | {"gather": gather and vars(gather), "second": second and vars(second)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[4600, 4648], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=381, help="the first of the sixteen")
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
    cells = [(part, arm) for part, arms in PARTS.items() for arm in arms]
    todo = [(s, arm, a.wirings + s % WIRINGS, part) for s in seeds for part, arm in cells]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:  # one seed to a worker: its lives share the noise drawn for it
        rows = pool.map(job, todo, chunksize=len(cells))
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = summed(rows)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    config = {
        "part": a.part,
        "parts": {k: list(v) for k, v in PARTS.items()},
        "arms": {x: made(x) for x in PARTS["add"]},
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"first": FIRST, "all": ALL, "start": START, "every": EVERY, "slots": SLOTS},
    }
    write_result("exp5.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
