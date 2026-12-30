"""Why does a chain over six places stop? Fill in the connections that seem to be missing.

    python research/assembly-chain/code/fill.py --out DIR --topology 648
    python research/assembly-chain/code/fill.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/fill.py --out DIR --across ROOT # all wirings in ROOT

The field and the teaching are those of far.py, with the growth rule "two". After learning, some
units of the next Assembly get next to nothing from the Assembly before. Here connections are put in
by hand, from outside the field, after the learning:

  learned    nothing is put in
  filled     every unit of the next Assembly is topped up to ``GOAL`` from the Assembly before; then
             all its inputs, the new ones too, are made weaker by one factor, so that it gets as
             much in all as it did. What is left from the Assembly before is therefore less than
             ``GOAL`` (1.6 on average, see ``into_filled``), less than the plan's wording says
  elsewhere  as many into the same units, but from units outside the six places
  backward   as "filled", but every place is given input from the place *after* it
  added      as "filled", with nothing made weaker (for reference)
  bare       as "filled", in the field before any learning (for reference)

"source" is a growth rule that the field follows by itself (the source of a new connection must have
just been driven by receptors, not the target): the best of about thirty that were tried.
Lines: ../notes/exp15_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import caused
import far
import felt
import grow
import nerve
import numpy as np
import order
import relay
import two

FIRST, NEEDED, SEEDS = 648, 32, (1884, 1896)
GOAL = 2.0
NAMES = far.NAMES
KINDS = ("learned", "filled", "elsewhere", "backward", "added", "bare", "source")
STEPWISE = ("learned", "filled")  # here every place is poked in turn, to look at each step alone
ARMS = ("fwd", "rev")
CONDITIONS = [(arm, kind) for kind in KINDS for arm in ARMS]
AGAINST = ("learned", "elsewhere", "backward")
JUDGED = (*(f"end_{k}" for k in AGAINST), "steps", "rule")
LEVEL = 1 - 0.05 / len(JUDGED)
FLAT_RULE = 0.25  # places; a smaller gain from the rule "source" is "no difference"


def links(learned: dict[tuple[int, int], float], new: np.ndarray) -> np.ndarray:
    """Rows of (source, target, weight): every exciting connection, old and grown."""
    old = [(s, t, w) for (s, t), w in learned.items()]
    return np.array(old + [tuple(r[:3]) for r in new], float).reshape(-1, 3)


def missing(
    have: np.ndarray, groups: list[np.ndarray], goal: float, weight: float, rng: Any, pool: Any = ()
) -> list[tuple[int, int, float]]:
    """What to put in so that each unit of a group gets ``goal`` from the group before it. With
    ``pool``, as many into the same units but from there. Never a connection that is there."""
    there = {(int(s), int(t)) for s, t, _ in have}
    exciting = set(have[:, 0].astype(int))
    out = []
    for a, b in zip(groups, groups[1:], strict=False):
        from_a = have[np.isin(have[:, 0], a)]
        near = [int(s) for s in a if s in exciting]
        for t in b.tolist():
            short = goal - from_a[from_a[:, 1] == t, 2].sum()
            free = [s for s in near if s != t and (s, t) not in there]
            k = min(int(np.ceil(max(0.0, short) / weight)), len(free))
            if len(pool):
                free = [int(s) for s in pool if s in exciting and s != t and (s, t) not in there]
            out += [(int(s), t, weight) for s in rng.permutation(free)[:k]]
    return out


def make_room(have: np.ndarray, put: list[tuple[int, int, float]]) -> tuple[np.ndarray, np.ndarray]:
    """Both sets of connections, made weaker so that every unit gets as much in all as before."""
    put_ = np.array(put, float).reshape(-1, 3)
    n = int(max(have[:, :2].max(), put_[:, :2].max(initial=0))) + 1
    before = np.bincount(have[:, 1].astype(int), have[:, 2], n)
    extra = np.bincount(put_[:, 1].astype(int), put_[:, 2], n)
    share = np.divide(before, before + extra, out=np.ones(n), where=extra > 0)
    out = [np.column_stack([x[:, :2], x[:, 2] * share[x[:, 1].astype(int)]]) for x in (have, put_)]
    return out[0], out[1]


def change(
    kind: str,
    learned: dict[tuple[int, int], float],
    new: np.ndarray,
    groups: list[np.ndarray],
    rng: Any,
    width: int,
) -> tuple[dict[tuple[int, int], float], np.ndarray, int]:
    """The field's old weights, its further connections (source, target, weight, delay), and how
    many were put in. ``groups``: the units of each Assembly on the path, in the taught order."""
    if kind in ("learned", "source"):
        return learned, new, 0
    have, path = links(learned, new), groups[::-1] if kind == "backward" else groups
    units = np.unique(have[:, 0]).astype(int)
    pool = np.setdiff1d(units, np.concatenate(groups)) if kind == "elsewhere" else ()
    put = missing(have, path, GOAL, grow.Growth().weight, rng, pool)
    if not put:
        return learned, new, 0
    kept, more = (have, np.array(put, float)) if kind == "added" else make_room(have, put)
    keys, n = list(learned), len(learned)
    more = np.column_stack([more, grow.delays(more[:, :2], width)])
    grown = np.column_stack([kept[n:], new[:, 3]]) if len(new) else np.zeros((0, 4))
    return dict(zip(keys, kept[:n, 2], strict=True)), np.concatenate([grown, more]), len(put)


def passed_on(have: np.ndarray, groups: list[np.ndarray]) -> list[float]:
    """For each step of the path: what a unit of the next Assembly gets from the one before."""
    return [
        float(have[np.isin(have[:, 0], a) & np.isin(have[:, 1], b), 2].sum() / len(b))
        for a, b in zip(groups, groups[1:], strict=False)
    ]


def use_source(live: Any, seed: int) -> None:
    """Like nerve.use, but it is the source that must have been driven by receptors."""
    m = nerve.Nerve()
    caused.use(live, caused.Caused("source", m.within_ms, kept=True), seed)
    times = (ct.c_double(m.open_ms), ct.c_double(m.after_ms))
    live.lib.sim_nerves(live.ptr, m.receptors, int(m.signal), *times, m.lines)


def life(args: tuple[Any, ...]) -> list[tuple[str, np.ndarray, np.ndarray, int, list[float]]]:
    """Teach once, then look at the answers with each kind of change made to the same field."""
    seed, arm, source, topology, owner, physics, at, path = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    names = NAMES if arm == "fwd" else NAMES[::-1]
    groups = [np.flatnonzero(owner == path[p]) for p in names]
    growth, cause = felt.RULES["two"]
    lives: list[Any] = []
    felt.Gate.install()
    ref = order.Field(physics, 0, 1, topology)

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, growth, seed, physics.width)
        use_source(live, seed) if source else felt.Gate.use(live, cause, seed)
        lives.append(live)

    rule = replace(order.RULE, window_ms=growth.reach_ms)
    taught = far.cycles(arm, seed, places)
    learned = order.train(seed, topology, taught, physics, rule, prepare)
    new = grow.born(lives[0])
    plain = {
        (int(s), int(t)): float(w) for s, t, w in zip(ref.src, ref.dst, ref.w, strict=True) if w > 0
    }
    out = []
    for i, kind in enumerate(KINDS):
        if (kind == "source") != source:
            continue
        start = (plain, np.zeros((0, 4))) if kind == "bare" else (learned, new)
        rng = np.random.default_rng([5_000_000 + seed, i, ARMS.index(arm)])
        weights, more, put = change(kind, *start, groups, rng, physics.width)
        poked = NAMES if kind in STEPWISE else (NAMES[0], NAMES[-1])
        starts = {p: places[p] for p in poked}
        rows, _, high = order.respond(
            seed, topology, owner, weights, far.RUN_MS, 0, physics, more, starts
        )
        rows = np.delete(rows, 1, 1)
        rows[:, 0] = np.array([0, *(NAMES.index(p) + 1 for p in poked)])[rows[:, 0]]
        out.append((kind, rows, high, put, passed_on(links(weights, more), groups)))
    return out


def collect(seeds: list[int], topology: int, jobs: int, physics: Any) -> dict[str, Any]:
    """As in far.py: teaches only if fresh seeds confirm that the chosen places differ."""
    with Pool(jobs, initializer=far.set_up) as pool:
        raw = order.exp1.find_assemblies(pool, topology, physics)
        owner = raw["owner"]
        todo = [(s, topology, owner, physics) for s in two.SCREEN]
        raw["screen"] = np.mean(pool.map(two.screen, todo, chunksize=1), 0)
        at = two.choose(raw["screen"], topology)
        raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
        if not at:
            return raw
        got = pool.map(two.life, [(s, None, topology, owner, physics, at) for s in seeds], 1)
        raw |= {f"before_{k}": v for k, v in far.pack(got, len(seeds)).items()}
        found = two.held_out(raw)
        if found["usable"]:
            path = found["place_assembly"]
            todo = [
                (s, arm, source, topology, owner, physics, at, path)
                for source in (False, True)
                for arm in ARMS
                for s in seeds
            ]
            raw |= pack(pool.map(life, todo, chunksize=1), todo, seeds)
    return raw


def pack(got: list[Any], todo: list[Any], seeds: list[int]) -> dict[str, np.ndarray]:
    shape = (len(CONDITIONS), len(seeds))
    highs, put, into = np.zeros(shape, np.float32), np.zeros(shape, int), np.zeros((*shape, 5))
    rows = []
    for (seed, arm, *_), kinds in zip(todo, got, strict=True):
        i = seeds.index(seed)
        for kind, r, high, n, w in kinds:
            c = CONDITIONS.index((arm, kind))
            rows.append(np.insert(np.insert(r, 0, i, 1), 0, c, 1))  # condition, life, poke, ...
            highs[c, i], put[c, i], into[c, i] = high[:, 1].max(), n, w
    events = np.asfortranarray(np.concatenate(rows).astype(np.uint16))
    return {"events": events, "highs": highs, "put": put, "into": into}


def ranks_agree(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman's rank correlation, equal values sharing their rank; 0 if one never varies."""
    a, b = ((v[:, None] > v).sum(1) + (v[:, None] == v).sum(1) / 2.0 for v in (x, y))
    return float(np.corrcoef(a, b)[0, 1]) if a.std() and b.std() else 0.0


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    path, n = [out["place_assembly"][p] for p in NAMES], len(raw["seeds"])
    last, long = len(NAMES), {}
    for kind in KINDS:
        got: dict[str, list[np.ndarray]] = {"start": [], "other": [], "rest": []}
        follows, into = [], []
        for arm in ARMS:
            c = CONDITIONS.index((arm, kind))
            on = two.came_on(raw["events"], c, last + 1, raw)
            way, first, far_end = (1, 1, last) if arm == "fwd" else (-1, last, 1)
            names = path[::way]
            for what, poke in (("start", first), ("other", far_end), ("rest", 0)):
                x = on[:, poke].reshape(-1, *on.shape[3:])
                got[what].append(far.length(x, names).reshape(n, -1))
            if kind in STEPWISE:
                for j in range(last - 1):
                    x = on[:, first + way * j].reshape(-1, *on.shape[3:])
                    reached = far.length(x, names[j : j + 2])
                    follows.append((reached == 2).sum() / max((reached >= 1).sum(), 1))
                into += raw["into"][c].mean(0).tolist()
        long[kind] = x = np.stack(got["start"])  # way, life, branch
        out[f"length_{kind}"], out[f"length_rest_{kind}"] = (
            boot(np.stack(got[k]).mean((0, 2))) for k in ("start", "rest")
        )
        out[f"length_other_{kind}"] = boot(np.stack(got["other"]).mean((0, 2)))
        for j in range(1, last + 1):
            out[f"reach{j}_{kind}"] = boot((x >= j).mean((0, 2)))
        out[f"reach{last}_rest_{kind}"] = boot((np.stack(got["rest"]) == last).mean((0, 2)))
        out[f"least_way_{kind}"] = round(float((x == last).mean((1, 2)).min()), 4)
        if kind in STEPWISE:
            out[f"follows_{kind}"] = [round(float(v), 4) for v in follows]
            out[f"into_{kind}"] = [round(v, 4) for v in into]
            out[f"steps_{kind}"] = round(ranks_agree(np.array(into), np.array(follows)), 4)
        mine = [i for i, c in enumerate(CONDITIONS) if c[1] == kind]
        out[f"put_{kind}"] = round(float(raw["put"][mine].mean()), 1)
        out[f"runaway_{kind}"] = int((raw["highs"][mine] >= 50).sum())
    ends = {k: (x == last).mean((0, 2)) for k, x in long.items()}
    for k in AGAINST:
        out[f"end_{k}"] = boot(ends["filled"] - ends[k])
    out["passes_cause"] = all(out[f"end_{k}"][1] > 0 for k in AGAINST)
    out["passes_end"] = out["passes_cause"] and out["least_way_filled"] >= far.SOME
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    for k, v in rows[0].items():
        if k.startswith(("passes_", "runaway_")):
            out[k] = int(col(k).sum())
        elif k.startswith("put_"):
            out[k] = round(float(col(k).mean()), 1)
        elif k.startswith("least_way_"):
            out[f"both_ways_{k[10:]}"] = int((col(k) >= far.SOME).sum())
        elif k.startswith("steps_") or (isinstance(v, list) and len(v) == 3):
            out[k] = amount.interval(col(k), LEVEL)
    out["rule"] = amount.interval(col("length_source") - col("length_learned"), LEVEL)
    out["steps"] = out["steps_learned"]
    x = out["rule"]
    many = relay.ENOUGH * len(rows)
    cause = all(out[f"end_{k}"][1] > 0 for k in AGAINST)
    return out | {
        "verdict": {
            "cause": cause,
            "general_cause": cause and out["passes_cause"] >= many,
            "general_end": cause and out["passes_end"] >= many,
            "steps": out["steps"][1] > 0,
            "rule": {
                "more": x[1] > 0,
                "less": x[2] < 0,
                "level": x[1] > -FLAT_RULE and x[2] < FLAT_RULE,
            },
        }
    }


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
    command = f"python research/assembly-chain/code/fill.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "goal": GOAL}
    config |= {"cycles": two.CYCLES, "level": LEVEL, "watch_ms": far.RUN_MS}
    config |= {"step_ms": far.STEP_MS, "some": far.SOME, "flat_rule": FLAT_RULE}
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
    far.set_up()
    main()
