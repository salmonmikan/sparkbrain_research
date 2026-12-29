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


def collect(pool: Any, d: Path, seeds: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """Every life of one wiring, and every moment an Assembly came on after a poke.

    lives: topology, seed, end, onward connections, new connections
    on: topology, seed, end, cut, branch, Assembly, ms
    """
    topology = json.loads((d / "summary.json").read_text())["topology"]
    with np.load(d / "raw.npz") as z:
        owner = z["owner"]
    todo = [(seed, topology, a, owner) for a, _ in amount.ENDS for seed in seeds]
    lives, on = [], []
    got = pool.imap(life, todo, chunksize=1)
    for (seed, _, a, _), (x, ways, new) in zip(todo, got, strict=True):
        key = (topology, seed, order.POKES.index(a))
        lives.append((*key, ways, new))
        for c, hit in enumerate(x):
            at = np.argwhere(hit)
            on.append(np.column_stack([np.tile([*key, c], (len(at), 1)), at]))
    return np.array(lives, np.int32), np.concatenate(on).astype(np.int16)


def wiring(d: Path, lives: np.ndarray, on: np.ndarray) -> dict[str, Any]:
    s = json.loads((d / "summary.json").read_text())
    who, out = s["place_assembly"], {"topology": s["topology"], "main": s["taught_grow20"][0]}
    lives, on = lives[lives[:, 0] == s["topology"]], on[on[:, 0] == s["topology"]]
    size = (order.BRANCHES, max(int(on[:, 5].max()), *who.values()) + 1, relay.RUN_MS)
    for c, cut in enumerate(CUTS):
        hit = []
        for seed, end in lives[:, 1:3]:
            a = order.POKES[end]
            x = np.zeros(size, bool)
            mine = on[(on[:, 1] == seed) & (on[:, 2] == end) & (on[:, 3] == c)]
            x[mine[:, 4], mine[:, 5], mine[:, 6]] = True
            hit.append(relay.relayed(x, who[a], who["M"], who[order.OTHER[a]]).mean())
        out[cut] = round(float(np.mean(hit)), 4)
    out["onward"], out["new"] = (round(float(lives[:, i].mean()), 1) for i in (3, 4))
    return out


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows])

    summary: dict[str, Any] = {"wirings": len(rows)}
    summary |= {k: amount.interval(col(k), 0.95) for k in CUTS}
    for k in CUTS[1:]:
        summary[f"all_minus_{k}"] = amount.interval(col("all") - col(k), 0.95)
    summary["no_other_minus_no_onward"] = amount.interval(col("no_other") - col("no_onward"), 0.95)
    return summary | {k: round(float(col(k).mean()), 1) for k in ("onward", "new")}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--root", type=Path, required=True, help="the wirings of the main run")
    p.add_argument("--seeds", type=int, nargs=2, default=[1600, 1608], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute the summary from raw.npz")
    a = p.parse_args()
    dirs = sorted(d.parent for d in a.root.glob("topology*/summary.json"))
    dirs = [d for d in dirs if json.loads((d / "summary.json").read_text())["usable"]]
    if a.check:
        with np.load(a.out / "raw.npz") as z:
            rows = [wiring(d, z["lives"], z["on"]) for d in dirs]
        for name, again in (("wirings", rows), ("summary", summarise(rows))):
            if json.loads(json.dumps(again)) != json.loads((a.out / f"{name}.json").read_text()):
                raise SystemExit(f"{a.out}/{name}.json does not match raw.npz")
        print("wirings.json and summary.json match raw.npz")
        return
    seeds = list(range(*a.seeds))
    with Pool(a.jobs) as pool:
        got = [collect(pool, d, seeds) for d in dirs]
    lives, on = (np.concatenate(x) for x in zip(*got, strict=True))
    rows = [wiring(d, lives, on) for d in dirs]
    summary = summarise(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(a.out / "raw.npz", lives=lives, on=on)
    (a.out / "wirings.json").write_text(json.dumps(rows, indent=1) + "\n")
    shown = order.exp1.shown
    extra = {
        "command": f"python research/assembly-chain/code/grown_cut.py --out {shown(a.out)} "
        f"--root {shown(a.root)} --seeds {a.seeds[0]} {a.seeds[1]}",
        "raw": [f"{shown(a.out)}/raw.npz"],
        "seeds": seeds,
        "config": {"cycles": 20, "kind": "grow", "inhibition": grown.INHIBITION, "cuts": CUTS},
    }
    order.record(a.out, summary, extra)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
