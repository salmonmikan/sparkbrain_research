"""Two taught orders: do they mix less when connections weaken whose target did not follow?

    python research/assembly-chain/code/unmix.py --out DIR --topology 482
    python research/assembly-chain/code/unmix.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/unmix.py --out DIR --across ROOT # all wirings in ROOT

The field, places, teaching and measures of two.py ("separate" only). What is new is the rule of
miss.py: a connection loses part of its weight each time its source fired and its target stayed
silent. ``lot`` takes as much, at the same times, from other connections of the same sources.
Each answer is watched for 250 ms, long enough to see runaway firing.
Lines: ../notes/exp10_plan_20261230.md.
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
import miss
import numpy as np
import order
import relay
import two

FIRST, SEEDS = 482, (1800, 1820)
MISS: dict[str, miss.Miss | None] = {
    "none": None,
    "miss": miss.Miss(0.05),
    "lot": miss.Miss(0.05, lot=True),
    "hard": miss.Miss(0.10),  # reference
}
LINKS = ("own", "cross", "rest")  # within one order, forward; from one order to the other; others
JUDGED = {"rule": ("miss", "none"), "which": ("miss", "lot")}
LEVEL = 1 - 0.05 / len(JUDGED)
OWN_FALL = 0.05

# two.py reads these when it runs, in the worker processes too (they are forked from this one)
two.RUN_MS = 250
two.CONDITIONS = [("separate", p, k) for k in MISS for p in two.PAIRS]
two.FIELDS = [("separate", k) for k in MISS]


def sort_links(new: np.ndarray, taught: list[tuple[str, ...]], places: dict[str, range]) -> Any:
    """Number and mean weight of the new connections per kind in LINKS. A column of the field
    belongs to the place whose receptors it holds."""
    at = np.full(two.WIDTH, -1)
    for i, o in enumerate(taught):
        for j, p in enumerate(o):
            at[list(places[p])] = 10 * i + j
    a, b = (at[new[:, i].astype(int) % two.WIDTH] for i in (0, 1))
    both = (a >= 0) & (b >= 0)
    own = both & (a // 10 == b // 10) & (b > a)
    cross = both & (a // 10 != b // 10)
    kinds = (own, cross, ~own & ~cross)
    return [(k.sum(), new[k, 2].mean() if k.any() else 0.0) for k in kinds]


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As two.life, with the rule of this condition; also what became of the new connections."""
    seed, condition, topology, owner, physics, at = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    task, pair, kind = condition
    g, m, lives = two.GROWTH["grow"], MISS[kind], []
    miss.install()
    ref = order.Field(physics, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, g, seed, physics.width)
        if m:
            miss.use(live, m, seed)
        lives.append(live)

    taught = two.cycles(task, pair, seed, places)
    rule = replace(order.RULE, window_ms=g.reach_ms)
    learned = order.train(seed, topology, taught, physics, rule, prepare)
    new = grow.born(lives[0])
    starts = {p: places[p] for p in two.POKED[1:]}
    rows, _, high = order.respond(
        seed, topology, owner, learned, two.RUN_MS, 0, physics, new, starts
    )
    links = sort_links(new, two.orders(task, pair), places)
    return np.delete(rows, 1, 1), high, new, links, miss.taken(lives[0])


def collect(seeds: list[int], topology: int, jobs: int, physics: Any) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        owner, n = raw["owner"], len(seeds)
        todo = [(s, topology, owner, physics) for s in two.SCREEN]
        raw["screen"] = np.mean(pool.map(two.screen, todo, chunksize=1), 0)
        at = two.choose(raw["screen"], topology)
        raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
        if not at:
            return raw
        got = pool.map(two.life, [(s, None, topology, owner, physics, at) for s in seeds], 1)
        raw |= {f"before_{k}": v for k, v in two.pack(got, n).items()}
        if two.held_out(raw)["usable"]:
            todo = [(s, c, topology, owner, physics, at) for c in two.CONDITIONS for s in seeds]
            got = pool.map(life, todo, chunksize=1)
            raw |= two.pack(got, n)
            raw["links"] = np.array([g[3] for g in got], np.float32).reshape(-1, n, len(LINKS), 2)
            raw["taken"] = np.array([g[4] for g in got], np.float32).reshape(-1, n)
    return raw


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out = two.summarise(raw, topology)
    if not out["usable"]:
        return out
    for i, kind in enumerate(MISS):
        mine = slice(2 * i, 2 * i + 2)
        many, weight = np.moveaxis(raw["links"][mine].astype(float), -1, 0)
        for j, k in enumerate(LINKS):
            out[f"links_{k}_{kind}"] = round(float(many[..., j].mean()), 1)
            total = (many[..., j] * weight[..., j]).sum()
            out[f"weight_{k}_{kind}"] = round(float(total / max(many[..., j].sum(), 1)), 4)
        out[f"taken_{kind}"] = round(float(raw["taken"][mine].mean()), 1)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    verdict: dict[str, Any] = {}
    for kind in MISS:
        for k in two.MEASURES:
            out[f"{k}_{kind}"] = amount.interval(col(f"{k}_separate_{kind}"), LEVEL)
        for k in ("passes", "runaway"):
            out[f"{k}_{kind}"] = int(col(f"{k}_separate_{kind}").sum())
        out[f"new_{kind}"] = round(float(col(f"new_separate_{kind}").mean()), 1)
        out[f"taken_{kind}"] = round(float(col(f"taken_{kind}").mean()), 1)
        for k in LINKS:
            out[f"links_{k}_{kind}"] = round(float(col(f"links_{k}_{kind}").mean()), 1)
            out[f"weight_{k}_{kind}"] = round(float(col(f"weight_{k}_{kind}").mean()), 4)
        enough = out[f"passes_{kind}"] >= relay.ENOUGH * len(rows)
        verdict[f"general_{kind}"] = bool(enough and out[f"lead_{kind}"][1] > 0)
    against = JUDGED | {"hard": ("hard", "none"), "any": ("lot", "none")}
    for what, (a, b) in against.items():
        for k in ("lead", "own", "other", "rest", "chain_lead"):
            both = col(f"{k}_separate_{a}") - col(f"{k}_separate_{b}")
            out[f"{what}_{k}"] = amount.interval(both, LEVEL)
        x = out[f"{what}_lead"]
        if what in JUDGED:
            level = x[1] > -amount.FLAT and x[2] < amount.FLAT
            verdict[what] = {"more": x[1] > 0, "less": x[2] < 0, "level": level}
    # less mixing: the other end comes on less often, and the own end hardly suffers
    verdict["less_mixing"] = bool(out["rule_other"][2] < 0 and out["rule_own"][1] > -OWN_FALL)
    return out | {"verdict": verdict}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=list(SEEDS), help="first, last + 1")
    p.add_argument("--topology", type=int, default=FIRST)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from raw.npz")
    p.add_argument("--across", type=Path, help="combine every wiring under this directory")
    a = p.parse_args()
    if a.check:
        old = json.loads((a.out / "summary.json").read_text())
        with np.load(a.out / "raw.npz") as z:
            again = json.loads(json.dumps(summarise(dict(z), old["topology"])))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown = order.exp1.shown
    command = f"python research/assembly-chain/code/unmix.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION}
    config |= {"cycles": two.CYCLES, "level": LEVEL, "reach_ms": two.REACH_MS}
    config |= {"watch_ms": two.RUN_MS, "own_fall": OWN_FALL}
    config["rules"] = {k: m and {"loss": m.loss, "lot": m.lot} for k, m in MISS.items()}
    seeds = list(range(*a.seeds))
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= two.NEEDED:  # the plan: fewer, no verdict
            summary |= over_wirings(used)
        extra = {
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=two.INHIBITION, width=two.WIDTH)
        raw = collect(seeds, a.topology, a.jobs, physics)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config |= {"topology": a.topology, "gap_ms": relay.GAP_MS, "branches": order.BRANCHES}
        config |= {k: getattr(order.RULE, k) for k in ("idle", "tau_ms", "idle_use")}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    order.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
