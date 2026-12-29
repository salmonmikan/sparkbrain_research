"""What tells the two continuations apart: the way through the middle, or a short cut to the end?

    python research/assembly-chain/code/two_cut.py --out DIR --root results/exp9

The "grow" fields of two.py are taught again, spike for spike the same, and then answer the same
pokes with some of the new connections taken away. Looked at after the main run.

  all        nothing taken away (as in the main run)
  no_short   those from each start straight to the end taught after it
  no_middle  those from the middles to the ends
  no_other   as many as no_short takes, drawn by lot from the others
  only_taught  all but those from a place to one that comes after it in the same taught order
  none       every new one

A place here is the columns that were poked, not an Assembly.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import grow
import numpy as np
import order
import two

CUTS = ("all", "no_short", "no_middle", "no_other", "only_taught", "none")
PHYSICS = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)
WAYS = [(t, p) for t in two.TASKS for p in two.PAIRS]


def leads(new: np.ndarray, pairs: set[tuple[str, str]], places: dict[str, range]) -> np.ndarray:
    """Which new connections go from the first to the second place of one of the pairs."""
    x, y = (new[:, i].astype(int) % two.WIDTH for i in (0, 1))
    out = np.zeros(len(new), bool)
    for a, b in pairs:
        out |= np.isin(x, places[a]) & np.isin(y, places[b])
    return out


def kept(new: np.ndarray, cut: str, both: Any, places: dict[str, range], rng: Any) -> np.ndarray:
    short = leads(new, {(a, b) for a, _, b in both}, places)
    if cut == "no_short":
        return ~short
    if cut == "no_middle":
        return ~leads(new, {(m, b) for _, m, b in both}, places)
    if cut == "only_taught":
        steps = {w for a, m, b in both for w in ((a, m), (m, b), (a, b))}
        return leads(new, steps, places)
    keep = np.full(len(new), cut != "none")
    if cut == "no_other":
        rest = np.flatnonzero(~short)
        keep[rng.choice(rest, min(int(short.sum()), len(rest)), replace=False)] = False
    return keep


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, list[int]]:
    """Per cut, poke, branch and place: did its Assembly come on in the window of two.py?"""
    seed, way, topology, owner, at, who = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    lives: list[Any] = []
    g = two.GROWTH["grow"]
    grow.install()
    ref = order.Field(PHYSICS, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, g, seed, two.WIDTH)
        lives.append(live)

    rule = replace(order.RULE, window_ms=g.reach_ms)
    taught = two.cycles(*way, seed, places)
    learned = order.train(seed, topology, taught, PHYSICS, rule, prepare)
    new = grow.born(lives[0])
    rng, both = np.random.default_rng(seed), two.orders(*way)
    starts = {p: places[p] for p in two.POKED[1:]}
    out = np.zeros((len(CUTS), len(two.POKED), order.BRANCHES, len(two.NAMES)), bool)
    took = []
    for c, cut in enumerate(CUTS):
        keep = kept(new, cut, both, places, rng)
        took.append(int((~keep).sum()))
        rows, *_ = order.respond(
            seed, topology, owner, learned, two.RUN_MS, 0, PHYSICS, new[keep], starts
        )
        rows = rows[(rows[:, 3] >= two.REACH_MS[0]) & (rows[:, 3] < two.REACH_MS[1])]
        for i, p in enumerate(two.NAMES):
            mine = rows[rows[:, 4] == who[p]]
            out[c, mine[:, 0], mine[:, 2], i] = True
    return out, took


def wiring(s: dict[str, Any], on: np.ndarray, took: np.ndarray) -> dict[str, Any]:
    """on: way, seed, cut, poke, branch, place."""
    out: dict[str, Any] = {"topology": s["topology"]}
    for t in two.TASKS:
        out[f"main_{t}"] = s[f"lead_{t}_grow"][0]
        ways = [i for i, w in enumerate(WAYS) if w[0] == t]
        for c, cut in enumerate(CUTS):
            x = []
            for i in ways:
                for start, _, end in two.orders(*WAYS[i]):
                    hit = on[i, :, c, two.POKED.index(start)].mean((0, 1))
                    other = "D" if end == "B" else "B"
                    x.append((hit[two.NAMES.index(end)], hit[two.NAMES.index(other)]))
            own, wrong = np.mean(x, 0)
            out |= {f"own_{t}_{cut}": round(float(own), 4)}
            out |= {f"other_{t}_{cut}": round(float(wrong), 4)}
            out |= {f"lead_{t}_{cut}": round(float(own - wrong), 4)}
            out |= {f"took_{t}_{cut}": round(float(took[ways][..., c].mean()), 1)}
    return out


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows])

    out: dict[str, Any] = {"wirings": len(rows)}
    for t in two.TASKS:
        for cut in CUTS:
            out |= {
                f"{k}_{t}_{cut}": amount.interval(col(f"{k}_{t}_{cut}"), 0.95)
                for k in ("own", "other", "lead")
            }
            out[f"took_{t}_{cut}"] = round(float(col(f"took_{t}_{cut}").mean()), 1)
        for a, b in (
            ("no_other", "no_short"),
            ("no_other", "no_middle"),
            ("all", "none"),
            ("only_taught", "all"),
        ):
            x = col(f"lead_{t}_{a}") - col(f"lead_{t}_{b}")
            out[f"{t}_{a}_minus_{b}"] = amount.interval(x, 0.95)
        for k in ("own", "other"):
            x = col(f"{k}_{t}_all") - col(f"{k}_{t}_only_taught")
            out[f"{k}_{t}_all_minus_only_taught"] = amount.interval(x, 0.95)
    return out


def teach_all(pairs: Any, seeds: list[int], jobs: int) -> tuple[np.ndarray, np.ndarray]:
    todo = []
    for d, s in pairs:
        with np.load(d / "raw.npz") as z:
            owner = z["owner"]
        rest = (s["topology"], owner, s["at"], s["place_assembly"])
        todo += [(seed, w, *rest) for w in WAYS for seed in seeds]
    with Pool(jobs) as pool:
        got = pool.map(life, todo, chunksize=1)
    size = (len(pairs), len(WAYS), len(seeds))
    on = np.array([x for x, _ in got]).reshape(*size, *got[0][0].shape)
    return on, np.array([x for _, x in got], np.int32).reshape(*size, len(CUTS))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--seeds", type=int, nargs=2, default=[1700, 1708], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--again", action="store_true", help="summarise the raw.npz already there")
    p.add_argument("--check", action="store_true", help="recompute the summary from raw.npz")
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    known = [json.loads((d / "summary.json").read_text()) for d in dirs]
    pairs = [(d, s) for d, s in zip(dirs, known, strict=True) if s["usable"]]
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            rows = [wiring(s, z["on"][i], z["took"][i]) for i, (_, s) in enumerate(pairs)]
        for name, again in (("wirings", rows), ("summary", summarise(rows))):
            if json.loads(json.dumps(again)) != json.loads((a.out / f"{name}.json").read_text()):
                raise SystemExit(f"{a.out}/{name}.json does not match raw.npz")
        print("wirings.json and summary.json match raw.npz")
        return
    seeds = list(range(*a.seeds))
    if a.again:
        with np.load(a.out / "raw.npz") as z:
            on, took = z["on"], z["took"]
        if on.shape[2] != len(seeds):
            raise SystemExit("--seeds does not match raw.npz")
    else:
        on, took = teach_all(pairs, seeds, a.jobs)
    rows = [wiring(s, on[i], took[i]) for i, (_, s) in enumerate(pairs)]
    summary = summarise(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", on=on, took=took)
    (a.out / "wirings.json").write_text(json.dumps(rows, indent=1) + "\n")
    shown = order.exp1.shown
    extra = {
        "command": f"python research/assembly-chain/code/two_cut.py --out {shown(a.out)} "
        f"--root {shown(a.root)} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"kind": "grow", "inhibition": two.INHIBITION, "cuts": CUTS},
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
