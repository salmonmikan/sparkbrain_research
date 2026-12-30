"""Can the field put in by itself the connections at which a chain over six places stops?

    python research/assembly-chain/code/closing.py --out DIR --topology 681
    python research/assembly-chain/code/closing.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/closing.py --out DIR --across ROOT # all wirings in ROOT

The field and the teaching are those of far.py. What differs is when new connections appear:

  two     the rule used so far (nerve.py, input from two receptors at once)
  lack    only at a unit that gets too little from what fired shortly before (lack.py)
  always  as "lack", without that condition: at every firing that follows a stimulus
  helped  as "lack", and while it is taught, the units of the Assembly at each poked place are made
          to fire 3 ms after the poke, by hand
  others  as "helped", but as many units from outside the six places are made to fire instead

"helped" and "others" use the Assemblies and the poked places, which the field is not told; they ask
why "lack" leaves gaps, not what the field can do. Lines: ../notes/exp16_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import json
import math
from dataclasses import asdict, replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import amount
import far
import felt
import fill
import grow
import lack
import numpy as np
import order
import relay
import two

FIRST, NEEDED, SEEDS = 681, 32, (1896, 1904)
NAMES, LAST = far.NAMES, len(far.NAMES)
WANT = (grow.Growth(need=1.0, most=60), lack.Lack())
RULES: dict[str, Any] = {
    "two": felt.RULES["two"],
    "lack": WANT,
    "always": (grow.Growth(need=1.0, most=45), lack.Lack(goal=math.inf)),
    "helped": WANT,
    "others": WANT,
}
KINDS = tuple(RULES)
CONDITIONS = [(a, k) for k in KINDS for a in ("fwd", "rev")] + [("shuf", "lack")]
HELP_MS, OWN_MS, PIECE_MS = 3.0, 15, 5  # OWN_MS after its own poke: "fired at its own poke"
# judged: (measure, more, less)
JUDGED = {
    "fills": ("length", "lack", "two"),
    "fills_end": ("end", "lack", "two"),
    "order_end": ("end", "lack", "shuffled"),
    "lacking": ("length", "lack", "always"),
    "silent": ("length", "helped", "others"),
}
LEVEL = 1 - 0.05 / len(JUDGED)
FLAT = {"length": 0.25, "end": 0.03}  # this small is "no difference"


class Gate:
    """All conditions run on the library that knows every rule."""

    install = staticmethod(lack.install)

    @staticmethod
    def use(live: Any, c: Any, seed: int) -> None:
        (lack if isinstance(c, lack.Lack) else felt.Gate).use(live, c, seed)


def helpers(
    kind: str, groups: dict[str, np.ndarray], exciting: np.ndarray, rng: Any
) -> dict[str, np.ndarray]:
    """Which units are made to fire with each place: its Assembly, or as many others."""
    if kind != "others":
        return groups if kind == "helped" else {}
    free = np.ones(len(exciting), bool)
    free[: two.WIDTH] = False  # not the receptors
    free[np.concatenate(list(groups.values()))] = False
    out = {}
    for p, g in groups.items():
        # as many exciting and as many inhibiting ones
        sorts = [(np.flatnonzero(free & (exciting == e)), (exciting[g] == e).sum()) for e in (0, 1)]
        out[p] = np.concatenate([rng.choice(a, min(n, len(a)), replace=False) for a, n in sorts])
    return out


def attend(live: Any, places: dict[str, range], extra: dict[str, np.ndarray]) -> list[Any]:
    """Makes ``extra`` fire with the pokes, and notes what fires within 5 ms pieces of each run.
    Returns the list that fills up with (pokes by place, spikes per piece and unit)."""
    of = {r: p for p, units in places.items() for r in units}
    put, run, seen, now = live.inject, live.run, [], {}

    def inject(rows: Any) -> None:
        rows = list(rows)
        put(rows)
        now.clear()
        now.update({of[r]: off for off, r, _ in rows[::-1]})
        more = [(off + HELP_MS, int(u)) for p, off in now.items() for u in extra.get(p, ())]
        if more:
            off, unit = np.array([m[0] for m in more], float), np.array([m[1] for m in more])
            strong = np.full(len(more), rows[0][2], float)
            pointers = (x.ctypes.data_as(ct.c_void_p) for x in (off, unit.astype(np.int32), strong))
            live.lib.sim_inject(live.ptr, len(more), *pointers)

    def pieces(ms: int) -> None:
        got = []
        for _ in range(ms // PIECE_MS):
            run(PIECE_MS)
            got.append(live.counts.copy())
        if now:
            seen.append((dict(now), np.array(got)))
            now.clear()

    live.inject, live.run = inject, pieces
    return seen


def fired(seen: list[Any], groups: dict[str, np.ndarray], first: str) -> float:
    """How much of an Assembly fired at the poke of its own place, the first place left out."""
    k = OWN_MS // PIECE_MS
    x = [
        (counts[int(off) // PIECE_MS :][:k, groups[p]] > 0).any(0).mean()
        for pokes, counts in seen
        for p, off in pokes.items()
        if p != first
    ]
    return float(np.mean(x))


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray, int, list[float], float]:
    seed, (arm, kind), topology, owner, physics, at, path = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = {p: np.flatnonzero(owner == path[p]) for p in NAMES}
    names = NAMES[::-1] if arm == "rev" else NAMES
    growth, cause = RULES[kind]
    lives: list[Any] = []
    Gate.install()
    ref = order.Field(physics, 0, 1, topology)
    exciting = np.isin(np.arange(ref.n), ref.src[ref.w > 0]).astype(int)
    rng = np.random.default_rng([6_000_000 + seed, topology])

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, growth, seed, physics.width)
        Gate.use(live, cause, seed)
        lives.extend([live, attend(live, places, helpers(kind, groups, exciting, rng))])

    rule = replace(order.RULE, window_ms=growth.reach_ms)
    learned = order.train(seed, topology, far.cycles(arm, seed, places), physics, rule, prepare)
    new = grow.born(lives[0])
    starts = {p: places[p] for p in far.POKED[1:]}
    rows, _, high = order.respond(
        seed, topology, owner, learned, far.RUN_MS, 0, physics, new, starts
    )
    into = fill.passed_on(fill.links(learned, new), [groups[p] for p in names])
    own = fired(lives[1], groups, names[0] if arm != "shuf" else "")
    return np.delete(rows, 1, 1), high, len(new), into, own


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
            todo = [(s, c, topology, owner, physics, at, path) for c in CONDITIONS for s in seeds]
            raw |= pack(pool.map(life, todo, chunksize=1), len(seeds))
    return raw


def pack(got: list[Any], n: int) -> dict[str, np.ndarray]:
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    each = {
        "highs": np.array([g[1][:, 1].max() for g in got], np.float32),
        "new": np.array([g[2] for g in got]),
        "into": np.array([g[3] for g in got]),
        "fired": np.array([g[4] for g in got]),
    }
    shaped = {k: v.reshape(len(CONDITIONS), n, *v.shape[1:]) for k, v in each.items()}
    # condition, life, poke, branch, ms, Assembly
    return shaped | {"events": np.asfortranarray(np.concatenate(rows).astype(np.uint16))}


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    path, n = [out["place_assembly"][p] for p in NAMES], len(raw["seeds"])
    on = {c: two.came_on(raw["events"], i, len(far.POKED), raw) for i, c in enumerate(CONDITIONS)}

    def run(arm: str, kind: str, poke: int, way: int) -> np.ndarray:
        x = on[arm, kind][:, poke]
        return far.length(x.reshape(-1, *x.shape[2:]), path[::way]).reshape(n, -1)

    long = {"shuffled": np.stack([run("shuf", "lack", 1, 1), run("shuf", "lack", 2, -1)])}
    for kind in KINDS:
        long[kind] = np.stack([run("fwd", kind, 1, 1), run("rev", kind, 2, -1)])
        back = np.stack([run("rev", kind, 1, 1), run("fwd", kind, 2, -1)])
        rest = np.stack([run("fwd", kind, 0, 1), run("rev", kind, 0, -1)])
        for what, x in (("reverse", back), ("rest", rest)):
            out[f"length_{what}_{kind}"] = boot(x.mean((0, 2)))
            out[f"end_{what}_{kind}"] = boot((x == LAST).mean((0, 2)))
        mine = [i for i, c in enumerate(CONDITIONS) if c[1] == kind and c[0] != "shuf"]
        out[f"into_{kind}"] = boot(raw["into"][mine].mean((0, 2)))
        out[f"weakest_{kind}"] = boot(raw["into"][mine].min(2).mean(0))
        out[f"fired_{kind}"] = boot(raw["fired"][mine].mean(0))
        out[f"new_{kind}"] = round(float(raw["new"][mine].mean()), 1)
        out[f"least_way_{kind}"] = round(float((long[kind] == LAST).mean((1, 2)).min()), 4)
        out[f"runaway_{kind}"] = int((raw["highs"][mine] >= 50).sum())
    out["runaway_shuffled"] = int((raw["highs"][CONDITIONS.index(("shuf", "lack"))] >= 50).sum())
    each = {"length": lambda x: x.mean((0, 2)), "end": lambda x: (x == LAST).mean((0, 2))}
    for kind, x in long.items():
        for j in range(2, LAST):
            out[f"reach{j}_{kind}"] = boot((x >= j).mean((0, 2)))
        for m, of in each.items():
            out[f"{m}_{kind}"] = boot(of(x))
    for name, (m, a, b) in JUDGED.items():
        out[name] = boot(each[m](long[a]) - each[m](long[b]))
    out["passes_further"] = out["fills"][1] > 0
    beats = out["fills_end"][1] > 0 and out["order_end"][1] > 0
    out["passes_end"] = beats and out["least_way_lack"] >= far.SOME
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    for k, v in rows[0].items():
        if k.startswith(("passes_", "runaway_")):
            out[k] = int(col(k).sum())
        elif k.startswith("new_"):
            out[k] = round(float(col(k).mean()), 1)
        elif k.startswith("least_way_"):
            out[f"both_ways_{k[10:]}"] = int((col(k) >= far.SOME).sum())
        elif isinstance(v, list) and len(v) == 3:
            out[k] = amount.interval(col(k), LEVEL)
    verdict: dict[str, Any] = {}
    for name, (m, _, _) in JUDGED.items():
        x = out[name]
        level = x[1] > -FLAT[m] and x[2] < FLAT[m]
        verdict[name] = {"more": x[1] > 0, "less": x[2] < 0, "level": level}
    many = relay.ENOUGH * len(rows)
    ends = verdict["fills_end"]["more"] and verdict["order_end"]["more"]
    verdict["general_further"] = verdict["fills"]["more"] and out["passes_further"] >= many
    verdict["general_end"] = ends and out["passes_end"] >= many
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
    command = f"python research/assembly-chain/code/closing.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION}
    config |= {"cycles": two.CYCLES, "level": LEVEL, "watch_ms": far.RUN_MS}
    config |= {"step_ms": far.STEP_MS, "some": far.SOME, "flat": FLAT, "help_ms": HELP_MS}
    config["rules"] = {
        k: {"need": g.need, "most": g.most}
        | {x: str(y) if y == math.inf else y for x, y in asdict(c).items()}
        for k, (g, c) in RULES.items()
    }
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
