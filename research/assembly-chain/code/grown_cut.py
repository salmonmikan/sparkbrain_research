"""Which of the new connections carry the taught chain? Looked at after the fact.

    python research/assembly-chain/code/grown_cut.py --out DIR --root results/exp8/inh2

The fields of grown.py ("grow", 20 cycles) are taught again, spike for spike the same, and
then answer the same pokes with some of the connections that appeared taken away:

  all      nothing taken away (as in the main run)
  none     every new one taken away; what the old ones learned stays
  no_onward  those from a taught place to the next taught place taken away
  no_other   as many of the others, drawn by lot, taken away
  only_onward  only those from a taught place to the next are left

A place here is the columns that were poked, not an Assembly.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import grow
import grown
import numpy as np
import order
import relay

CUTS = ("all", "none", "no_onward", "no_other", "only_onward")
PHYSICS = order.FieldPhysics(inhibition=grown.INHIBITION)


def onward(new: np.ndarray, arm: str) -> np.ndarray:
    """Does a new connection lead from one place to the one taught right after it?"""
    x, y = (new[:, i].astype(int) % grow.WIDTH for i in (0, 1))
    steps = zip(arm, arm[1:], strict=False)
    ways = [np.isin(x, order.PLACES[a]) & np.isin(y, order.PLACES[b]) for a, b in steps]
    return np.logical_or(*ways)


def kept(on: np.ndarray, cut: str, rng: Any) -> np.ndarray:
    keep = np.ones(len(on), bool)
    if cut == "none":
        keep[:] = False
    elif cut == "no_onward":
        keep = ~on
    elif cut == "only_onward":
        keep = on
    elif cut == "no_other":
        rest = np.flatnonzero(~on)
        keep[rng.choice(rest, min(int(on.sum()), len(rest)), replace=False)] = False
    return keep


def life(args: tuple[int, int, str, np.ndarray]) -> tuple[list[np.ndarray], int, int]:
    seed, topology, end, owner = args
    arm, lives = relay.WAYS[end][0], []
    grow.install()
    ref = order.Field(PHYSICS, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, grown.GROWTH["grow"], seed)
        lives.append(live)

    cycles = relay.cycles(arm, seed, 20)
    learned = order.train(seed, topology, cycles, PHYSICS, grown.WIDE, prepare)
    new = grow.born(lives[0])
    new = new[new[:, 2] > 0]
    on, rng = onward(new, arm), np.random.default_rng(seed)
    out = []
    for cut in CUTS:
        extra = new[kept(on, cut, rng)]
        rows, _, _ = order.respond(seed, topology, owner, learned, relay.RUN_MS, 0, PHYSICS, extra)
        rows = np.delete(rows, 1, 1)
        x = np.zeros((order.BRANCHES, int(owner.max()) + 1, relay.RUN_MS), bool)
        mine = rows[rows[:, 0] == order.POKES.index(end)]
        x[mine[:, 1], mine[:, 3], mine[:, 2]] = True
        out.append(x)
    return out, int(on.sum()), len(new)


def wiring(pool: Any, d: Path, seeds: list[int]) -> dict[str, Any]:
    s = json.loads((d / "summary.json").read_text())
    with np.load(d / "raw.npz") as z:
        owner = z["owner"]
    who, out = s["place_assembly"], {"topology": s["topology"], "main": s["taught_grow20"][0]}
    todo = [(seed, s["topology"], a, owner) for a, _ in amount.ENDS for seed in seeds]
    got = pool.map(life, todo, chunksize=1)
    for c, cut in enumerate(CUTS):
        hit = []
        for (_, _, a, _), (x, _, _) in zip(todo, got, strict=True):
            b = order.OTHER[a]
            hit.append(relay.relayed(x[c], who[a], who["M"], who[b]).mean())
        out[cut] = round(float(np.mean(hit)), 4)
    out["onward"] = round(float(np.mean([g[1] for g in got])), 1)
    out["new"] = round(float(np.mean([g[2] for g in got])), 1)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--seeds", type=int, nargs=2, default=[1600, 1608], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    dirs = [d for d in dirs if json.loads((d / "summary.json").read_text())["usable"]]
    seeds = list(range(*a.seeds))
    with Pool(a.jobs) as pool:
        rows = [wiring(pool, d, seeds) for d in dirs]

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows])

    summary: dict[str, Any] = {"wirings": len(rows)}
    summary |= {k: amount.interval(col(k), 0.95) for k in CUTS}
    for k in CUTS[1:]:
        summary[f"all_minus_{k}"] = amount.interval(col("all") - col(k), 0.95)
    summary["no_other_minus_no_onward"] = amount.interval(col("no_other") - col("no_onward"), 0.95)
    summary |= {k: round(float(col(k).mean()), 1) for k in ("onward", "new")}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "wirings.json").write_text(json.dumps(rows, indent=1) + "\n")
    shown = order.exp1.shown
    extra = {
        "command": f"python research/assembly-chain/code/grown_cut.py --out {shown(a.out)} "
        f"--root {shown(a.root)} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(d)}/summary.json" for d in dirs],
        "seeds": seeds,
        "config": {"cycles": 20, "kind": "grow", "inhibition": grown.INHIBITION, "cuts": CUTS},
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
