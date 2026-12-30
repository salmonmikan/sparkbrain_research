"""Two taught orders: do they mix less when connections grow only where the stimulus struck?

    python research/assembly-chain/code/struck.py --out DIR --topology 511
    python research/assembly-chain/code/struck.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/struck.py --out DIR --across ROOT # all wirings in ROOT

The field, places, teaching and measures of two.py ("separate" only), watched for 250 ms as in
unmix.py. What is new is caused.py: a pair of firings counts for growth only if the stimulus
caused the later one directly. ``few`` lets as many connections grow from pairs drawn by lot out of
all firing; ``lot`` grows them at the same targets and times from sources drawn by lot.
Lines: ../notes/exp11_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import caused
import grow
import numpy as np
import order
import relay
import two
from unmix import LINKS, sort_links  # first: it sets two.py's conditions, we set ours below

FIRST, SEEDS = 511, (1820, 1836)
Rule = tuple[grow.Growth, caused.Caused]
RULES: dict[str, Rule] = {
    "none": (grow.Growth(), caused.Caused("all")),  # counts every pair, as before
    "direct": (grow.Growth(need=2.0), caused.Caused("target")),
    "few": (grow.Growth(need=1.0), caused.Caused("all", share=2e-4)),
    "lot": (grow.Growth(need=2.0, lot=True), caused.Caused("target")),
    "loose": (grow.Growth(need=1.0), caused.Caused("target")),  # reference
}
JUDGED = {"rule": ("direct", "none"), "which": ("direct", "few")}
AGAINST = JUDGED | {"source": ("direct", "lot"), "loose": ("loose", "none")}
LEVEL = 1 - 0.05 / len(JUDGED)
OWN_FALL = 0.05
LESS = {"less_mixing": "rule"}  # verdicts: does this comparison lower the other end only?
# arrival.py sets these and the names above to run its own rules through this file
SCRIPT, GATE = "struck.py", caused

# two.py reads these when it runs, in the worker processes too (they are forked from this one)
two.RUN_MS = 250
two.CONDITIONS = [("separate", p, k) for k in RULES for p in two.PAIRS]
two.FIELDS = [("separate", k) for k in RULES]


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As two.life, with the rule of this condition; also what the new connections grew from."""
    seed, condition, topology, owner, physics, at = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    task, pair, kind = condition
    (g, c), lives = RULES[kind], []
    GATE.install()
    ref = order.Field(physics, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, g, seed, physics.width)
        GATE.use(live, c, seed)
        lives.append(live)

    taught = two.cycles(task, pair, seed, places)
    rule = replace(order.RULE, window_ms=g.reach_ms)
    learned = order.train(seed, topology, taught, physics, rule, prepare)
    new, tally = grow.born(lives[0]), caused.tally(lives[0])
    starts = {p: places[p] for p in two.POKED[1:]}
    rows, _, high = order.respond(
        seed, topology, owner, learned, two.RUN_MS, 0, physics, new, starts
    )
    kinds = two.orders(task, pair)
    links = sort_links(new, kinds, places)
    # the same sorting, for how often the pairs were counted (caused.tally) in each kind
    from_ = [sort_links(np.c_[new[:, :2], tally[:, i]], kinds, places) for i in range(4)]
    counts = [[n * mean for n, mean in col] for col in from_]
    return np.delete(rows, 1, 1), high, new, links, counts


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
            tally = np.array([g[4] for g in got], np.float32)  # life, who was direct, kind
            raw["tally"] = tally.reshape(-1, n, 4, len(LINKS))
    return raw


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out = two.summarise(raw, topology)
    if not out["usable"]:
        return out
    for i, kind in enumerate(RULES):
        mine = slice(2 * i, 2 * i + 2)
        many, weight = np.moveaxis(raw["links"][mine].astype(float), -1, 0)
        for j, k in enumerate(LINKS):
            out[f"links_{k}_{kind}"] = round(float(many[..., j].mean()), 1)
            total = (many[..., j] * weight[..., j]).sum()
            out[f"weight_{k}_{kind}"] = round(float(total / max(many[..., j].sum(), 1)), 4)
        tally = raw["tally"][mine].astype(float).sum((0, 1))
        for j, k in enumerate(LINKS):  # share of counts with neither firing caused directly
            out[f"spread_{k}_{kind}"] = round(float(tally[0, j] / max(tally[:, j].sum(), 1)), 4)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    verdict: dict[str, Any] = {}
    for kind in RULES:
        for k in two.MEASURES:
            out[f"{k}_{kind}"] = amount.interval(col(f"{k}_separate_{kind}"), LEVEL)
        for k in ("passes", "runaway"):
            out[f"{k}_{kind}"] = int(col(f"{k}_separate_{kind}").sum())
        out[f"new_{kind}"] = round(float(col(f"new_separate_{kind}").mean()), 1)
        for k in LINKS:
            out[f"links_{k}_{kind}"] = round(float(col(f"links_{k}_{kind}").mean()), 1)
            out[f"weight_{k}_{kind}"] = round(float(col(f"weight_{k}_{kind}").mean()), 4)
            out[f"spread_{k}_{kind}"] = round(float(col(f"spread_{k}_{kind}").mean()), 4)
        enough = out[f"passes_{kind}"] >= relay.ENOUGH * len(rows)
        verdict[f"general_{kind}"] = bool(enough and out[f"lead_{kind}"][1] > 0)
    for what, (a, b) in AGAINST.items():
        for k in ("lead", "own", "other", "rest", "chain_lead"):
            both = col(f"{k}_separate_{a}") - col(f"{k}_separate_{b}")
            out[f"{what}_{k}"] = amount.interval(both, LEVEL)
        x = out[f"{what}_lead"]
        if what in JUDGED:
            level = x[1] > -amount.FLAT and x[2] < amount.FLAT
            verdict[what] = {"more": x[1] > 0, "less": x[2] < 0, "level": level}
    # less mixing: the other end comes on less often, and the own end hardly suffers
    for name, what in LESS.items():
        kept = out[f"{what}_own"][1] > -OWN_FALL
        verdict[name] = bool(out[f"{what}_other"][2] < 0 and kept)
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
    command = f"python research/assembly-chain/code/{SCRIPT} --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION}
    config |= {"cycles": two.CYCLES, "level": LEVEL, "reach_ms": two.REACH_MS}
    config |= {"watch_ms": two.RUN_MS, "own_fall": OWN_FALL}
    config["rules"] = {
        k: {"need": g.need, "lot": g.lot} | {x: y for x, y in asdict(c).items() if y is not None}
        for k, (g, c) in RULES.items()
    }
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
