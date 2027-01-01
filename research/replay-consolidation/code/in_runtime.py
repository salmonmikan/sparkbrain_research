"""Do the two rules that went into the runtime as switches still do there what they did here?

    python research/replay-consolidation/code/in_runtime.py --out DIR [--topology 320 322 ...]
    python research/replay-consolidation/code/in_runtime.py --quiet --out DIR

An observation on wirings the experiments already used, not a test. ``grow`` (new connections,
assembly-chain experiment 8) and ``own`` (the field's own firing makes a used connection fade
more slowly, experiment 4 here) are run with the settings and the inhibition of the experiments
and with those the runtime starts with (``--learn use``). The lives run on the C kernel of the
experiments; test_in_runtime.py checks that the runtime's switches give the same spikes and
weights. One order is taught for 10 s, then the field is alone for 20 minutes. ``through``:
how often a poke on the first place runs through the middle to the last one, in a field that
starts afresh with these connections and no longer learns; ``back``: the same from the last
place, the way that was not taught. ``--quiet`` runs only the fields where connections grow, with
the experiment's settings and with those of today, and then lets nothing at all fire for 10
minutes, as experiment 4 did: a runtime field that is alone never falls that silent by itself.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import give
import keep
import numpy as np
from grown import WIDE
from keep import grow, order, relay

TOPOLOGIES, SEEDS, ALONE_MS, PART_MS = (320, 322, 324, 326, 328, 329), 4, 1_200_000, 60_000
QUIET_MS = 600_000
FILL_MIN = (1, 2, 5, 10, 20)
# RECOMMENDED of the runtime: --learn use
TODAY = replace(WIDE, window_ms=20.0, tau_ms=10_000.0, refill_ms=1000.0, refill_hz=4.0)
RULES = {"experiment": WIDE, "today": TODAY, "today, 60 ms": replace(TODAY, window_ms=60.0)}
WHAT = [(inh, rule, g) for inh in (4.0, 2.0) for rule in RULES for g in (0, 8)]
QUIET = [(4.0, "today", 8), (2.0, "experiment", 8)]
OWN = (0.0, 0.1)
GROWTH = grow.Growth(weight=0.65 * 0.34 * 3.0)


def field(seed: int, topology: int, physics: Any, rule: Any, most: int, own: float, ms: int) -> Any:
    """A field on the C kernel with the two switches set as in the runtime."""
    ref = order.Field(physics, 0, 1, topology)
    live = order.FastLive(physics, 1_000_000 + seed, order.UsePlasticity(rule), ms, topology)
    if most:
        grow.use(live, ref.src, ref.dst, ref.w, replace(GROWTH, most=most), seed)
    if own:
        live.lib.sim_apart(live.ptr)
        live.switch(replace(rule, idle_use=own))
    return live


def runs(rows: np.ndarray, who: dict[str, int], a: str, b: str) -> float:
    k = max(rows[:, 4].max(), max(who.values())) + 1 if len(rows) else max(who.values()) + 1
    on = np.zeros((order.BRANCHES, k, relay.RUN_MS), bool)
    x = rows[(rows[:, 0] == order.POKES.index(a)) & (rows[:, 1] == 0)]
    on[x[:, 2], x[:, 4], x[:, 3]] = True
    return float(relay.relayed(on, who[a], who["M"], who[b]).mean())


def life(args: tuple[Any, ...]) -> dict[str, Any]:
    seed, topology, owner, who, arm, inh, rule, most, own, quiet = args
    give.install()
    physics = order.FieldPhysics(inhibition=inh)
    taught = order.TRAIN_SETTLE_MS + order.PAIRS * order.EVERY_MS + order.REST_MS
    live = field(seed, topology, physics, RULES[rule], most, own, taught + ALONE_MS + QUIET_MS)
    out: dict[str, Any] = {"arm": arm, "grown": [], "full": [], "through": [], "back": []}
    live.run(order.TRAIN_SETTLE_MS)
    for pokes in relay.cycles(arm, seed, order.PAIRS):
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    ref = order.Field(physics, 0, 1, topology)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    for stage in range(3 if quiet else 2):
        if stage == 2:
            keep.hear(live, np.zeros(0), np.zeros(0, np.int32), QUIET_MS)
        elif stage:
            counts = np.zeros(live.n)
            for _ in range(ALONE_MS // PART_MS):
                live.run(PART_MS)
                counts = live.counts
            out["rate_hz"] = float(counts.sum() / live.n / (PART_MS / 1000))  # the last minute
        old = dict(zip(keys, live._get()[0][: len(keys)], strict=True))
        new = grow.born(live) if most else np.zeros((0, 4))
        out["grown"].append(len(new))
        births = np.bincount(new[:, 1].astype(int), minlength=live.n)
        out["full"].append(int((births >= most).sum()) if most else 0)
        rows, _, _ = order.respond(seed, topology, owner, old, relay.RUN_MS, 0, physics, new)
        out["through"].append(runs(rows, who, arm[0], arm[2]))
        out["back"].append(runs(rows, who, arm[2], arm[0]))
    return out


def fill(args: tuple[int, int]) -> dict[str, Any]:
    """How fast the 8 places of every unit fill up while the three places are touched on and on,
    in an order that keeps changing, with the settings of today."""
    seed, topology = args
    give.install()
    physics = order.FieldPhysics(inhibition=4.0)
    ms = order.TRAIN_SETTLE_MS + FILL_MIN[-1] * PART_MS
    live = field(seed, topology, physics, TODAY, 8, 0.0, ms)
    live.run(order.TRAIN_SETTLE_MS)
    out: dict[str, Any] = {"topology": topology, "seed": seed, "grown": [], "full": []}
    per_min = PART_MS // order.EVERY_MS
    for k, pokes in enumerate(relay.cycles("shuffled", seed, FILL_MIN[-1] * per_min), 1):
        live.inject(pokes)
        live.run(order.EVERY_MS)
        if k % per_min == 0 and k // per_min in FILL_MIN:
            births = np.bincount(grow.born(live)[:, 1].astype(int), minlength=live.n)
            out["grown"].append(int(births.sum()))
            out["full"].append(int((births >= 8).sum()))
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--topology", type=int, nargs="+", default=list(TOPOLOGIES))
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args()
    what, stages = (QUIET, ("taught", "alone", "quiet")) if a.quiet else (WHAT, ("taught", "alone"))
    began, lives, skipped = time.time(), [], []
    with Pool(a.jobs) as pool:
        for inh in (4.0, 2.0):
            physics = order.FieldPhysics(inhibition=inh)
            todo = []
            for top in a.topology:
                raw = order.exp1.find_assemblies(pool, top, physics)
                first = [(s, "before", top, raw["owner"], physics) for s in range(1600, 1608)]
                raw |= {"seeds": np.arange(8), "rates": np.zeros((1, 8))}
                rows = [np.insert(np.insert(np.delete(r[0], 1, 1), 0, j, 1), 0, 0, 1)
                        for j, r in enumerate(pool.map(relay.life, first))]  # fmt: skip
                found = relay.places(relay.came_on(raw | {"events": np.concatenate(rows)})[0])
                if not found["usable"]:
                    skipped.append({"inhibition": inh, "topology": top})
                    continue
                todo += [
                    (seed, top, raw["owner"], found["place_assembly"], arm)
                    + (i, rule, most, own, a.quiet)
                    for i, rule, most in what if i == inh
                    for own in OWN for arm in keep.TAUGHT for seed in range(1600, 1600 + SEEDS)
                ]  # fmt: skip
            for t, x in zip(todo, pool.map(life, todo, chunksize=1), strict=True):
                about = dict(zip(("inhibition", "rule", "grow", "own"), t[5:9], strict=True))
                lives.append({"topology": t[1], "seed": t[0]} | about | x)
        tops = [] if a.quiet else a.topology
        filling = pool.map(fill, [(s, t) for t in tops for s in (1600, 1601)])
    table = []
    for inh, rule, most in what:
        for own in OWN:
            same = (inh, rule, most, own)
            x = [r for r in lives if (r["inhibition"], r["rule"], r["grow"], r["own"]) == same]
            if not x:
                continue
            row = dict(zip(("inhibition", "rule", "grow", "own"), same, strict=True))
            for k in ("through", "back", "grown", "full"):
                v = np.array([r[k] for r in x], float).mean(0)
                row |= {f"{k}_{s}": round(x, 3) for s, x in zip(stages, v, strict=True)}
            wirings = sorted({r["topology"] for r in x})
            for s, k in enumerate(stages):  # wirings where the taught way leads
                lead = [np.mean([r["through"][s] - r["back"][s] for r in x if r["topology"] == w])
                        for w in wirings]  # fmt: skip
                row[f"leads_{k}"] = f"{int((np.array(lead) > 0.1).sum())}/{len(wirings)}"
            row["rate_hz"] = round(float(np.mean([r["rate_hz"] for r in x])), 2)
            table.append(row)
            print(json.dumps(row))
    a.out.mkdir(parents=True, exist_ok=True)
    config = {"topologies": a.topology, "seeds": [1600, 1600 + SEEDS], "alone_ms": ALONE_MS}
    config |= {"rules": {k: vars(r) for k, r in RULES.items()}, "skipped": skipped}
    config |= {"quiet_ms": QUIET_MS if a.quiet else 0}
    fills = {k: np.mean([r[k] for r in filling], 0).tolist() for k in ("grown", "full") if filling}
    config["fill_minutes"] = FILL_MIN
    shown = order.exp1.shown(a.out)
    tops = " ".join(map(str, a.topology))
    extra = {
        "command": f"python research/replay-consolidation/code/in_runtime.py --out {shown}"
        f"{' --quiet' * a.quiet} --topology {tops}",
        "seeds": list(range(1600, 1600 + SEEDS)), "config": config, "raw": [f"{shown}/lives.json"],
    }  # fmt: skip
    (a.out / "lives.json").write_text(
        "[\n" + ",\n".join(json.dumps(r) for r in lives) + "\n]\n", encoding="utf-8"
    )
    extra["theme"] = "replay-consolidation"
    out = {"table": table} | ({"fill": fills, "fill_lives": filling} if filling else {})
    order.record(a.out, out, extra)
    print(fills)
    print(round(time.time() - began), "s")


if __name__ == "__main__":
    main()
