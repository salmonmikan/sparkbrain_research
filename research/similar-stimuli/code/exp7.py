"""Experiment 7: recall falls when four stimuli become twelve. Because each comes more rarely, or
because there are more of them?

    python research/similar-stimuli/code/exp7.py --out OUT --seeds 5000 5048 --wirings 461
    python research/similar-stimuli/code/exp7.py --out OUT --check     # recompute from raw

The stimuli and the asking are those of exp5.py. The first four come either often (all through
life as if alone) or rarely (as rarely as when eight more come); the eight others come or not:

            the others stay away    the others come
    often   few                     crowd
    rarely  thin                    add

few and add are the lives of exp5.py. thin is add with nothing in the turns of the others. crowd
is few with the others in between, halfway to the next turn, at the times they have in add.
fifth is thin with one and the same stimulus in all turns of the others.
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

# before near.py puts surprise-birth, which has an exp2.py to an exp7.py, on the path
import exp6

# isort: split
import numpy as np
from exp1 import ALONE_MS, GAP_MS, SMALL, TRIES, UNITS, VARIED, boot, load, write_result
from exp5 import ALL, EVERY, FIRST, KINDS, SLOTS, START, WIRINGS, YOUNG, timetable, world
from life import GAP
from near import Touch, alter, came, clean

ARMS = ("proven", "second")
PARTS = ("few", "add", "thin", "crowd", "fifth")
SETTLED = tuple(SLOTS - n * EVERY for n in (3, 2, 1))  # all twelve are coming; and at the end
STEP = GAP + 2  # ms one coming takes, before the wait
MEAN = "mean"  # of the two arms: what the plan judges
PAIRS = {  # what stands against what, both ways round
    "rarer_alone": ("thin", "few"),
    "rarer_among": ("add", "crowd"),
    "more_often": ("crowd", "few"),
    "more_rarely": ("add", "thin"),
    "both": ("add", "few"),
    "filled": ("fifth", "thin"),
    "kinds": ("add", "fifth"),
}


def turns(part: str, seed: int) -> list[tuple[int | None, int | None]]:
    """For each slot: who comes at its start, and who halfway through it."""
    # one draw for all: up to START the five lives are the same
    few, add = (timetable(p, np.random.default_rng([seed, 71])) for p in ("few", "add"))
    if part == "few":
        return [(i, None) for i in few]
    if part == "crowd":
        return [(i, j if j >= FIRST else None) for i, j in zip(few, add, strict=True)]
    other = {"thin": lambda _: None, "fifth": lambda _: FIRST, "add": lambda i: i}[part]
    return [(i if i < FIRST else other(i), None) for i in add]


def job(args: tuple[Any, ...], build: Any = None) -> dict[str, Any]:
    seed, arm, topology, part = args
    rng = np.random.default_rng([seed, 51])
    cues, rests, foils = world(rng)
    asks = [[alter(k, c, rng) for k in KINDS] for c in cues]
    # how a stimulus comes the n-th time is the same in every life of this seed
    own = [np.random.default_rng([seed, 72, i]) for i in range(ALL)]
    given = [[alter(str(r.choice(VARIED)), c, r) for _ in range(SLOTS)]
             for r, c in zip(own, cues, strict=True)]  # fmt: skip
    order = turns(part, seed)
    life = (build or exp6.build)(seed, arm, ALONE_MS + SLOTS * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    here = sorted({i for pair in order for i in pair if i is not None})
    # in few: when the first four have come as often as they will have by the end of the others
    even = sum(i is not None and i < FIRST for i, _ in turns("thin", seed))
    asked: list[Any] = []
    times, last = [0] * ALL, [-1.0] * ALL

    def ask(slot: int, who: list[int], when: str) -> None:
        touches = [x for i in who for x in asks[i]]
        if when == "end":
            touches += [clean(x) for x in foils] + [Touch((), ())]
        hits = came(life, touches, rests, TRIES, seed + 10**6)[0].tolist()
        names = [(i, k) for i in who for k in KINDS]
        names += [(-1, "foil")] * len(foils) + [(-1, "none")]
        asked.extend([when, slot, i, k, h] for (i, k), h in zip(names, hits, strict=False))

    def give(i: int, at: float) -> None:
        life.give(given[i][times[i]], rests[i], str(i))
        times[i], last[i] = times[i] + 1, at

    first = list(range(FIRST))
    for slot, (i, j) in enumerate(order):
        if slot >= START and (slot - START) % EVERY == 0 and (slot - START) // EVERY < ALL - FIRST:
            ask(slot, first, "on_the_way")
        if slot in SETTLED:
            ask(slot, first, "settled")
        if part == "few" and slot == even:
            ask(slot, first, "even")
        if i is None:
            life.run(STEP)
        else:
            give(i, slot)
        if j is None:
            life.run(GAP_MS)
        else:
            life.run((GAP_MS - STEP) // 2)
            give(j, slot + 0.5)
            life.run((GAP_MS - STEP) // 2)
        for who in (i, j):
            if who is not None and times[who] == YOUNG:
                ask(slot + 1, [who], "young")
    ask(SLOTS, here, "end")
    units = [(x.label, life.g.entries[x.unit]) for x in life.at.values()]
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    return {
        "seed": seed, "arm": arm, "topology": topology, "varied": True, "part": part,
        "cues": cues, "rests": rests, "times": times, "asked": asked, "alive": life.alive,
        "since": [SLOTS - x if x >= 0 else None for x in last],
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        # of each born unit alive at the end: whose, how much is left of its entries, its record
        "left": [[x, round(float(e.now.sum() / e.born.sum()), 4), e.right, e.wrong]
                 for x, e in units],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
        "verdicts": life.verdicts, "seconds": life.seconds, "ms": life.g.t,
    } | life.more()  # fmt: skip


def measure(r: dict[str, Any]) -> dict[str, float]:
    """One life, as shares of tries. ``small``: the four small changes. All of the first four
    unless it says late."""
    by: dict[tuple[str, int], dict[int, dict[str, list[int]]]] = {}
    for when, slot, i, k, h in r["asked"]:
        by.setdefault((when, slot if when in ("on_the_way", "settled") else 0), {}).setdefault(
            i, {}
        )[k] = h
    q: dict[str, float] = {}

    def add(name: str, got: dict[int, dict[str, list[int]]], who: range = range(FIRST)) -> None:
        hs = [(i, got[i]) for i in who if i in got]
        if not hs:
            return
        q[f"small_{name}"] = float(np.mean([h[k][i] for i, h in hs for k in SMALL])) / TRIES
        q[f"clean_{name}"] = float(np.mean([h["clean"][i] for i, h in hs])) / TRIES
        # another of the first four came, though this one was asked
        wrong = [sum(h[k][:FIRST]) - h[k][i] * (i < FIRST) for i, h in hs for k in SMALL]
        q[f"wrong_{name}"] = float(np.mean(wrong)) / (FIRST - 1) / TRIES
        every = [sum(h[k]) - h[k][i] for i, h in hs for k in SMALL]
        q[f"wrong_any_{name}"] = float(np.mean(every)) / TRIES

    late = range(FIRST, ALL)
    add("end", by["end", 0])
    if r["part"] in ("add", "crowd"):
        add("end_late", by["end", 0], late)
        add("young_late", by["young", 0], late)
    add("young", by["young", 0])
    add("even", by.get(("even", 0), {}))
    way = sorted(s for w, s in by if w == "on_the_way")
    for n, s in enumerate(way):
        add(f"way_{n}", by["on_the_way", s])
    # the end and three askings before it, 2.5 minutes apart: less noise than the end alone
    for n, s in enumerate(SETTLED):
        add(f"settled_{n}", by["settled", s])
    for k in ("small", "clean", "wrong", "wrong_any"):
        four = [q[f"{k}_end"], *(q[f"{k}_settled_{n}"] for n in range(len(SETTLED)))]
        q[f"{k}_settled"] = float(np.mean(four))
    foil = [h for _, _, i, k, h in r["asked"] if k == "foil"]
    q["foil"] = float(np.mean(foil)) / TRIES
    q["times"] = float(np.mean(r["times"][:FIRST]))
    q["alive_end"], q["alive_most"] = float(np.mean(r["alive"][-60:])), float(max(r["alive"]))
    firsts = {str(i) for i in range(FIRST)}
    q["alive_own"] = float(sum(x in firsts and died is None for _, x, died in r["births"]))
    own = [x for x in r["left"] if x[0] in firsts]
    q["left_own"] = float(np.mean([x[1] for x in own])) if own else 0.0
    q["left_widest"] = float(  # of each stimulus the unit that has most left
        np.mean([max([x[1] for x in own if x[0] == i], default=0.0) for i in firsts])
    )
    q["births"], (q["hz"], q["max_hz"]) = float(len(r["births"])), r["hz"]
    q["was_right"], q["was_wrong"] = (float(x) for x in r["verdicts"])
    q["taken"] = r["taken"]
    return q


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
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
    for p in PARTS:
        both = [mean[f"{arm}_{p}"] for arm in ARMS]
        mean[f"{MEAN}_{p}"] = {k: np.mean([q[k] for q in both], axis=0) for k in both[0]}
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        s[a]["max_hz_ever"] = max(q["max_hz"] for lives in w.values() for q in lives)
    for arm in (*ARMS, MEAN):
        m = {p: mean[f"{arm}_{p}"] for p in PARTS}
        d = {
            name: {k: m[x][k] - m[y][k] for k in m[x] if k in m[y]}
            for name, (x, y) in PAIRS.items()
        }
        keys = d["both"]
        d["rarer"] = {k: (d["rarer_alone"][k] + d["rarer_among"][k]) / 2 for k in keys}
        d["more"] = {k: (d["more_often"][k] + d["more_rarely"][k]) / 2 for k in keys}
        d["rarer-more"] = {k: d["rarer"][k] - d["more"][k] for k in keys}
        d["together"] = {k: d["rarer_among"][k] - d["rarer_alone"][k] for k in keys}
        # few, asked when the first four had come as often as in all of thin
        d["same_times"] = {"small": m["few"]["small_end"] - m["few"]["small_even"]}
        s |= {f"{arm}: {name}": {k: boot(v) for k, v in q.items()} for name, q in d.items()}
    return json.loads(json.dumps(s))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5000, 5048], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=461, help="the first of the sixteen")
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
    cells = [(part, arm) for part in PARTS for arm in ARMS]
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
        "parts": list(PARTS),
        "arms": {
            x: {"narrow": vars(exp6.ARMS[x][0]), "prove": vars(exp6.ARMS[x][1])} for x in ARMS
        },
        "wirings": sorted({t for _, _, t, _ in todo}),
        "schedule": {"first": FIRST, "all": ALL, "start": START, "every": EVERY, "slots": SLOTS},
    }
    write_result("exp7.py", a, seeds, config, summary)


if __name__ == "__main__":
    main()
