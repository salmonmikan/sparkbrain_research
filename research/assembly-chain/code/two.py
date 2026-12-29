"""Two taught orders in one field: does each poked place lead to its own continuation?

    python research/assembly-chain/code/two.py --out DIR --topology 320
    python research/assembly-chain/code/two.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/two.py --out DIR --across ROOT # all wirings in ROOT

A field three times as wide as before is taught A -> M -> B and C -> N -> D ("separate") or
A -> M -> B and C -> M -> D ("shared"), mixed, and again with the ends B and D exchanged. Only A or
only C is then poked. What counts is how often the end taught after that start comes on, minus how
often the end taught after the other start does; averaged over both pairings, where the places lie
cancels out. Lines: ../notes/exp9_plan_20261229.md.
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
import relay

WIDTH, INHIBITION, CYCLES = 48, 2.0, 20  # cycles: per order
FIRST, NEEDED, SEEDS = 447, 24, (1700, 1716)
NAMES = ("A", "M", "B", "C", "N", "D")
STEPS = (("A", "M"), ("M", "B"), ("M", "D"), ("C", "M"), ("C", "N"), ("N", "B"), ("N", "D"))
SIZE, APART, FAR = 4, 5, 20  # receptors of a place; between two starts at least; a step at most
SCREEN, DRAWS = range(900, 904), 40_000
RUN_MS, REACH_MS, STEP_MS = 120, (10, 80), 40
POKED = ("none", "A", "C")
GROWTH = {
    "grow": grow.Growth(),
    "long": grow.Growth(reach_ms=100.0),
    "lot": grow.Growth(lot=True),
}
TASKS, PAIRS = ("separate", "shared"), ("X", "Y")
CONDITIONS = [(t, p, k) for t in TASKS for k in GROWTH for p in PAIRS]
FIELDS = [(t, k) for t in TASKS for k in GROWTH]
# judged: does the shared middle cost the difference, and does a longer trace bring it back?
JUDGED = {
    "middle": ("separate_grow", "shared_grow"),
    "trace": ("shared_long", "shared_grow"),
}
AGAINST = JUDGED | {
    "trace_separate": ("separate_long", "separate_grow"),
    "middle_long": ("separate_long", "shared_long"),
    "where_separate": ("separate_grow", "separate_lot"),
    "where_shared": ("shared_grow", "shared_lot"),
}
LEVEL = 1 - 0.05 / len(JUDGED)


def orders(task: str, pair: str) -> list[tuple[str, str, str]]:
    b, d = ("B", "D") if pair == "X" else ("D", "B")
    return [("A", "M", b), ("C", "M" if task == "shared" else "N", d)]


def cycles(task: str, pair: str, seed: int, places: dict[str, range]) -> list[Any]:
    """Both orders CYCLES times, in an order drawn per life."""
    both = orders(task, pair)
    turn = np.random.default_rng(4_000_000 + seed).permutation([0, 1] * CYCLES)
    taught = [
        [(relay.GAP_MS * i, r, c) for i, p in enumerate(o) for _, r, c in order.poke(places[p])]
        for o in both
    ]
    return [taught[k] for k in turn]


# ---------------------------------------------------------------- choosing the places


def screen(args: tuple[int, int, np.ndarray, Any]) -> np.ndarray:
    """Share of trials in which each Assembly comes on: no poke, then every possible place."""
    seed, topology, owner, physics = args
    spots = {str(s): range(s, s + SIZE) for s in range(physics.width - SIZE + 1)}
    rows, *_ = order.respond(seed, topology, owner, None, order.DIRECT_MS, 0, physics, places=spots)
    on = np.zeros((len(spots) + 1, order.BRANCHES, owner.max() + 1), bool)
    on[rows[:, 0], rows[:, 2], rows[:, 4]] = True
    return on.mean(1)


def clear(share: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per place its Assembly, and how much more often it comes on than for the other places."""
    n = len(share)
    over = np.array([share[i] - np.delete(share, i, 0).max(0) for i in range(n)])
    return over.argmax(1), over.max(1)


def choose(share: np.ndarray, topology: int) -> dict[str, int]:
    """First receptor of each place: the clearest of DRAWS sets. Empty if none works."""
    over = share[1:] - share[0]
    rng = np.random.default_rng(topology)
    n, best, out = len(NAMES), 0.0, {}
    for _ in range(DRAWS):
        at = np.sort(rng.integers(0, len(over) - APART * (n - 1), n)) + APART * np.arange(n)
        at = dict(zip(NAMES, rng.permutation(at).tolist(), strict=True))
        if any(abs(at[a] - at[b]) > FAR for a, b in STEPS):
            continue
        who, c = clear(over[list(at.values())])
        if len(set(who)) == n and c.min() > best:
            best, out = float(c.min()), at
    return out


# ---------------------------------------------------------------- running


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Onsets (poke, branch, ms, Assembly), firing held, and the new connections."""
    seed, condition, topology, owner, physics, at = args
    places = {p: range(s, s + SIZE) for p, s in at.items()}
    if condition is None:
        rows, _, high = order.respond(
            seed, topology, owner, None, RUN_MS, 0, physics, places=places
        )
        return np.delete(rows, 1, 1), high, np.zeros((0, 4))
    task, pair, kind = condition
    g, lives = GROWTH[kind], []
    grow.install()
    ref = order.Field(physics, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, g, seed, physics.width)
        lives.append(live)

    taught = cycles(task, pair, seed, places)
    rule = replace(order.RULE, window_ms=g.reach_ms)
    learned = order.train(seed, topology, taught, physics, rule, prepare)
    new = grow.born(lives[0])
    starts = {p: places[p] for p in POKED[1:]}
    rows, _, high = order.respond(seed, topology, owner, learned, RUN_MS, 0, physics, new, starts)
    return np.delete(rows, 1, 1), high, new


def pack(got: list[Any], n: int) -> dict[str, np.ndarray]:
    # condition, life, poke, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    return {
        "events": np.asfortranarray(np.concatenate(rows).astype(np.uint8)),
        "highs": np.array([g[1][:, 1].max() for g in got], np.float32).reshape(-1, n),
        "new": np.array([len(g[2]) for g in got], np.int32).reshape(-1, n),
    }


def collect(seeds: list[int], topology: int, jobs: int, physics: Any) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    with Pool(jobs) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        owner = raw["owner"]
        todo = [(s, topology, owner, physics) for s in SCREEN]
        raw["screen"] = np.mean(pool.map(screen, todo, chunksize=1), 0)
        at = choose(raw["screen"], topology)
        raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
        if not at:
            return raw
        got = pool.map(life, [(s, None, topology, owner, physics, at) for s in seeds], 1)
        raw |= {f"before_{k}": v for k, v in pack(got, len(seeds)).items()}
        if held_out(raw)["usable"]:
            todo = [(s, c, topology, owner, physics, at) for c in CONDITIONS for s in seeds]
            raw |= pack(pool.map(life, todo, chunksize=1), len(seeds))
    return raw


# ---------------------------------------------------------------- reading the result


def came_on(events: np.ndarray, condition: int, pokes: int, raw: dict[str, Any]) -> np.ndarray:
    """(life, poke, branch, Assembly, ms) onsets."""
    ev = events[events[:, 0] == condition].astype(int)
    k = int(raw["owner"].max()) + 1
    on = np.zeros((len(raw["seeds"]), pokes, order.BRANCHES, k, RUN_MS), bool)
    on[ev[:, 1], ev[:, 2], ev[:, 3], ev[:, 5], ev[:, 4]] = True
    return on


def held_out(raw: dict[str, Any]) -> dict[str, Any]:
    if "before_events" not in raw:
        return {"usable": False}
    on = came_on(raw["before_events"], 0, len(NAMES) + 1, raw)
    share = on[..., : order.DIRECT_MS].any(-1).mean((0, 2))
    who, c = clear(share[1:] - share[0])
    return {
        "usable": bool(len(set(who)) == len(NAMES) and c.min() >= order.CLEAR),
        "at": dict(zip(NAMES, raw["at"].tolist(), strict=True)),
        "place_assembly": dict(zip(NAMES, who.tolist(), strict=True)),
        "clear": round(float(c.min()), 4),
    }


def relayed(on: np.ndarray, a: int, middles: tuple[int, ...], b: int) -> np.ndarray:
    """Per trial (trial, Assembly, ms): a within 20 ms of the poke, a middle within 40 ms after
    it, b within 40 ms after that: the pace that was taught, or faster."""
    first = on[:, a, : relay.GAP_MS // 2]
    out = np.zeros(len(on), bool)
    for i in np.flatnonzero(first.any(1)):
        t = int(first[i].argmax()) + 1
        for m in middles:
            for x in np.flatnonzero(on[i, m, t : t + STEP_MS]):
                out[i] |= on[i, b, t + x + 1 : t + x + 1 + STEP_MS].any()
    return out


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= held_out(raw)
    if not out["usable"]:
        return out
    who, lives = out["place_assembly"], len(raw["seeds"])
    rng = np.random.default_rng(topology)
    for task, kind in FIELDS:
        got: dict[str, list[np.ndarray]] = {}
        name = f"{task}_{kind}"
        for pair in PAIRS:
            c = CONDITIONS.index((task, pair, kind))
            on = came_on(raw["events"], c, len(POKED), raw)
            reach = on[..., REACH_MS[0] : REACH_MS[1]].any(-1)  # life, poke, branch, Assembly
            for start, _, end in orders(task, pair):
                p, other = POKED.index(start), "D" if end == "B" else "B"
                own, wrong, rest = (
                    reach[:, p, :, who[end]],
                    reach[:, p, :, who[other]],
                    reach[:, 0, :, who[end]],
                )
                flat = on[:, p].reshape(-1, *on.shape[3:])
                middles = tuple(sorted({who["M"], who["M" if task == "shared" else "N"]}))
                swapped = order.swapped(flat, rng)
                chain = [
                    relayed(x, who[start], middles, who[e])
                    for x, e in ((flat, end), (flat, other), (swapped, end))
                ]
                chain = [x.reshape(lives, -1) for x in chain]
                for k, v in {
                    "own": own,
                    "other": wrong,
                    "rest": rest,
                    f"lead_{start}": own.astype(int) - wrong,
                    "gain": own.astype(int) - rest,
                    "only_own": own & ~wrong,
                    "only_other": wrong & ~own,
                    "chain_own": chain[0],
                    "chain_other": chain[1],
                    "chain_lead": chain[0].astype(int) - chain[1],
                    "chain_null": chain[2],
                }.items():
                    got.setdefault(k, []).append(v.mean(-1))
        got["lead"] = [*got["lead_A"], *got["lead_C"]]
        s = {k: boot(np.mean(v, 0)) for k, v in got.items()}
        out |= {f"{k}_{name}": v for k, v in s.items()}
        both = [CONDITIONS.index((task, p, kind)) for p in PAIRS]
        out[f"new_{name}"] = round(float(raw["new"][both].mean()), 1)
        # Only the quiet time before the pokes: the answers are too short (see two_runaway.py).
        out[f"runaway_{name}"] = int((raw["highs"][both] >= 50).sum())
        out[f"passes_{name}"] = bool(
            s["lead"][1] > 0 and s["gain"][1] > 0 and min(s["lead_A"][0], s["lead_C"][0]) > 0
        )
    return out


MEASURES = ("own", "other", "rest", "lead", "lead_A", "lead_C", "gain", "only_own", "only_other")
MEASURES += ("chain_own", "chain_other", "chain_lead", "chain_null")


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    verdict: dict[str, Any] = {}
    for task, kind in FIELDS:
        name = f"{task}_{kind}"
        out |= {f"{k}_{name}": amount.interval(col(f"{k}_{name}"), LEVEL) for k in MEASURES}
        out |= {f"{k}_{name}": int(col(f"{k}_{name}").sum()) for k in ("passes", "runaway")}
        out[f"new_{name}"] = round(float(col(f"new_{name}").mean()), 1)
        enough = out[f"passes_{name}"] >= relay.ENOUGH * len(rows)
        verdict[f"general_{name}"] = bool(enough and out[f"lead_{name}"][1] > 0)
    for what, (a, b) in AGAINST.items():
        x = amount.interval(col(f"lead_{a}") - col(f"lead_{b}"), LEVEL)
        out[f"{what}_lead"] = x
        out[f"{what}_chain"] = amount.interval(
            col(f"chain_lead_{a}") - col(f"chain_lead_{b}"), LEVEL
        )
        if what in JUDGED:
            level = x[1] > -amount.FLAT and x[2] < amount.FLAT
            verdict[what] = {"more": x[1] > 0, "less": x[2] < 0, "level": level}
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
    command = f"python research/assembly-chain/code/two.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": WIDTH, "inhibition": INHIBITION, "cycles": CYCLES}
    config |= {"level": LEVEL, "reach_ms": REACH_MS, "step_ms": STEP_MS, "far": FAR}
    config["kinds"] = {k: {"reach_ms": g.reach_ms, "lot": g.lot} for k, g in GROWTH.items()}
    seeds = list(range(*a.seeds))
    if a.across:
        dirs = sorted(d.parent for d in a.across.glob("topology*/summary.json"))
        rows = [json.loads((d / "summary.json").read_text()) for d in dirs]
        used = [r for r in rows if r["usable"]]
        summary: dict[str, Any] = {"run": len(rows), "usable": len(used)}
        if len(used) >= NEEDED:  # the plan: fewer, no verdict
            summary |= over_wirings(used)
        extra = {
            "command": f"{command} --across {shown(a.across)}",
            "raw": [f"{shown(d)}/summary.json" for d in dirs],
        }
    else:
        physics = order.FieldPhysics(inhibition=INHIBITION, width=WIDTH)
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
