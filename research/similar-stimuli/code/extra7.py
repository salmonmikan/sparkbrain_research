"""Looked at after the main run of experiment 7; not in the plan.

    python research/similar-stimuli/code/extra7.py results/exp7_extra.json    # about 20 minutes

At the end of a life, on frozen copies, one thing at a time is put back, and the first four are
asked again with the same noise. What brings recall back is where it was lost.

as_is: nothing. entries: the links into their born units are as strong as at birth.
out: the links out of their born units are as strong as at birth. alone: the born units of all
other stimuli are gone. field: the field's own links are as before any learning. The pilot's
wirings, fresh seeds.
"""

from __future__ import annotations

import ctypes as ct
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import exp7

# isort: split
import exp6
import numpy as np
from exp1 import ROOT, SMALL, TRIES, boot
from exp5 import FIRST, KINDS, world
from narrow import lib
from near import alter, came, clone

SEEDS, WIRINGS, PARTS = range(340, 364), 8, ("few", "add", "thin", "crowd", "fifth")
BACK = ("as_is", "entries", "out", "alone", "field", "entries+alone", "entries+field")


def put_back(life: Any, what: str) -> Any:
    """A copy of the field as it is now, with these things put back."""
    g = clone(life.g)
    firsts = {str(i) for i in range(FIRST)}

    def weigh(unit: int, source: int, w: float) -> None:
        lib().sim_enter(g.ptr, int(unit), int(source), ct.c_double(w))

    for unit, spark in life.at.items():
        mine = spark.label in firsts
        if "alone" in what and not mine:
            g.death(unit)
        if "entries" in what and mine:
            e = life.g.entries[unit]
            for u, w in zip(e.source, e.born, strict=True):
                weigh(unit, u, w)
        if what == "out" and mine:
            g.hit(unit, spark.target)
    if "field" in what:
        s = g.state()
        for u, v, w in zip(s["src"][: g.m], s["dst"][: g.m], g.w0, strict=True):
            weigh(v, u, w)
    return g


def one(args: tuple[int, str, str]) -> dict[str, Any]:
    seed, arm, part = args
    lives: list[Any] = []
    build = exp6.build

    def kept(*a: Any) -> Any:
        lives.append(build(*a))
        return lives[-1]

    exp6.build = kept
    try:
        r = exp7.job((seed, arm, 900 + seed % WIRINGS, part))
    finally:
        exp6.build = build
    rng = np.random.default_rng([seed, 51])
    cues, rests, _ = world(rng)
    asks = [[alter(k, c, rng) for k in KINDS] for c in cues]
    touches = [x for i in range(FIRST) for x, k in zip(asks[i], KINDS, strict=True) if k in SMALL]
    got = {}
    for what in BACK:
        g = put_back(lives[0], what)
        hits = came(SimpleNamespace(g=g), touches, rests, TRIES, seed + 2 * 10**6)[0]
        own = [hits[n, n // len(SMALL)] for n in range(len(touches))]
        got[what] = float(np.mean(own)) / TRIES
    return {"seed": seed, "arm": arm, "part": part, "topology": r["topology"], "got": got}


def made_with() -> dict[str, Any]:
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    arms = {x: {"narrow": vars(exp6.ARMS[x][0]), "prove": vars(exp6.ARMS[x][1])} for x in exp7.ARMS}
    wirings = [900 + i for i in range(WIRINGS)]
    config = {"parts": PARTS, "arms": arms, "wirings": wirings, "back": BACK, "tries": TRIES}
    return {"commit": commit or "unknown", "config": config}


def main() -> None:
    out = Path(sys.argv[1])
    todo = [(s, arm, part) for s in SEEDS for arm in exp7.ARMS for part in PARTS]
    with Pool(4) as pool:
        rows = pool.map(one, todo, chunksize=len(PARTS))
    table: dict[str, Any] = {}
    for part in PARTS:
        by: dict[int, list[dict[str, float]]] = {}
        for r in rows:
            if r["part"] == part:
                by.setdefault(r["topology"], []).append(r["got"])
        mean = {w: np.array([np.mean([q[w] for q in by[t]]) for t in sorted(by)]) for w in BACK}
        table[part] = {w: boot(x) for w, x in mean.items()}
        table[f"{part}: gain"] = {w: boot(x - mean["as_is"]) for w, x in mean.items()}
    seeds = [SEEDS[0], SEEDS[-1] + 1]
    text = json.dumps({**made_with(), "seeds": seeds, "summary": table, "rows": rows})
    out.write_text(json.dumps(json.loads(text), indent=1) + "\n")
    for k, v in table.items():
        print(k, {w: [round(float(y), 3) for y in x] for w, x in v.items()})


if __name__ == "__main__":
    main()
