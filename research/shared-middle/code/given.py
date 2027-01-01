"""Cells that fire for "came from there, and now here", put in by hand: do the two ways part?

    python research/shared-middle/code/given.py --out DIR --topology 1370
    python research/shared-middle/code/given.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/given.py --out DIR --across ROOT # all wirings in ROOT

A -> M -> B and C -> M -> D are taught as in crossing.py. Then, before reading, eight cells per way
are given ears and an outlet by someone who knows the orders. They lose all connections they had.

  taught  nothing is added
  pair    a set hears the receptors of its start, 40 ms late, and those of the middle: together they
          fire it, and it reaches the end taught after its start about 40 ms later, when it is due
  now     the same number of cells and connections, but the ears hear only the middle
  before  the ears hear only the start, 40 ms late
  bare    as ``pair``, in a field that was taught nothing

Read by poking the start and, 40 ms later, the middle ("both"), the start alone or the middle alone.
Lines: ../notes/exp2_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import amount
import crossing
import numpy as np
import order
import two

FIRST, NEEDED, SEEDS = 1370, 32, (9840, 9846)
SIZE, EAR, OUT, NEAR_MS = 8, 0.3, 1.0, 3.0
ADDED = ("taught", "pair", "now", "before")
JOBS = [(t, p) for t in ("shared", "separate", None) for p in two.PAIRS]
FIELDS = [f"{a}_shared" for a in ADDED] + ["taught_separate", "bare_shared"]
READS = [(i, poke) for i in (0, 1) for poke in ("start", "mid", "both")] + [(0, "none")]
JUDGED = ("pair_taught", "pair_now", "pair_lead")
LEVEL = 1 - 0.05 / len(JUDGED)


def fields_of(task: str | None) -> list[str]:
    """What is read after this teaching."""
    if task is None:
        return ["bare_shared"]
    return ["taught_separate"] if task == "separate" else [f"{a}_shared" for a in ADDED]


def idle_cells(field: Any, at: dict[str, int]) -> np.ndarray:
    """Units that excite others, are no receptors and lie above no chosen place."""
    ok = np.zeros(base.PHYSICS.n_units, bool)
    ok[field.src[field.w > 0]] = True
    ok[: two.WIDTH] = False
    for first in at.values():
        ok[base.zone(first)] = False
    return np.flatnonzero(ok)


def wires(name: str, cells: np.ndarray, ways: Any, at: dict[str, int]) -> np.ndarray:
    """Rows of (source, target, weight, delay) for one set of cells per way."""
    kind, out = name.split("_")[0], []
    for units, way in zip(cells, ways, strict=True):
        ears = {"now": [(1, 2)], "before": [(0, 2)]}.get(kind, [(0, 1), (1, 1)])
        for u in units:
            for k, times in ears:
                late = NEAR_MS + (base.GAP if k == 0 else 0)
                rows = range(at[way[k]], at[way[k]] + two.SIZE)
                out += [(r, u, EAR * times, late) for r in rows]
            out += [(u, v, OUT, base.GAP - NEAR_MS) for v in base.zone(at[way[-1]])]
    return np.array(out, float)


class Given(base.Reader):
    """The taught field with these cells in it; everything they were connected to is gone."""

    def __init__(self, seed: int, topology: int, learned: Any, new: Any, added: Any) -> None:
        cells = np.unique(added[:, 1][added[:, 0] < two.WIDTH]).astype(int)
        mine = np.isin(new[:, 0], cells) | np.isin(new[:, 1], cells)
        rows = np.concatenate([new[~mine], added])
        # the reader looks weights up by (source, target): where an old connection joins the same
        # two units, its learned weight would replace the one given here
        given_to = {(int(x), int(y)) for x, y in added[:, :2]}
        learned = learned and {k: w for k, w in learned.items() if k not in given_to}
        super().__init__(seed, topology, learned, rows, order.BRANCHES)
        f, given = self.field, np.zeros(len(self.field.w), bool)
        for s, k in zip(*np.unique(added[:, 0], return_counts=True), strict=True):
            given[np.flatnonzero(f.src == s)[-k:]] = True  # field.py puts these last
        old = (np.isin(f.src, cells) | np.isin(f.dst, cells)) & ~given
        f.w = np.where(old, 0.0, f.w)
        order.lib().sim_weights(f.ptr, order._d(f.w))


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Onsets (field, read, branch, ms, Assembly) and, per field, read and set, the share of its
    cells that fired in the 20 ms after the last poke."""
    seed, (task, pair), topology, owner, at = args
    ways = base.orders(task or "shared", pair)
    learned, new = None, np.zeros((0, 4))
    if task:
        taught = [base.stroke("".join(w), at) for w in ways]
        learned, new = base.teach(seed, topology, [taught[k] for k in base.turns(seed)])
    names, groups = fields_of(task), [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    idle = idle_cells(order.Field(base.PHYSICS, 0, 1, topology), at)
    cells = np.random.default_rng(6_000_000 + seed).permutation(idle)[: 2 * SIZE].reshape(2, SIZE)
    todo = [(crossing.schedule(poke, ways[i], at), None) for i, poke in READS]
    rows, rang = [], np.zeros((len(names), len(READS), 2))
    for a, name in enumerate(names):
        if name.startswith("taught"):
            f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
        else:
            f = Given(3_000_000 + seed, topology, learned, new, wires(name, cells, ways, at))
        for b, row in enumerate(f.read(todo)):
            for k, (t, u) in enumerate(row):
                who, ms = np.nonzero(base.onsets(t, u, groups, base.RUN_MS))
                n, last = len(ms), base.GAP if READS[k][1] == "both" else 0
                rows.append(np.stack([np.full(n, x) for x in (a, k, b)] + [ms, who], 1))
                on = base.fired(t, u, last, last + 20)
                rang[a, k] += [on[c].mean() / order.BRANCHES for c in cells]
    return np.concatenate(rows), rang


def places(
    pool: Any, seeds: list[int], topology: int, choose: Any = two.choose
) -> tuple[dict[str, Any], dict[str, int]]:
    """As in crossing.collect: the Assemblies, the places, and a test of them with fresh seeds."""
    raw = order.exp1.find_assemblies(pool, topology, base.PHYSICS)
    owner = raw["owner"]
    todo = [(s, topology, owner, base.PHYSICS) for s in two.SCREEN]
    raw["screen"] = np.mean(pool.map(two.screen, todo, chunksize=1), 0)
    at = choose(raw["screen"], topology)
    raw |= {"at": np.array(list(at.values()), int), "seeds": np.array(seeds)}
    if at:
        todo = [(s, None, topology, owner, base.PHYSICS, at) for s in seeds]
        got = two.pack(pool.map(two.life, todo, 1), len(seeds))
        raw |= {f"before_{k}": v for k, v in got.items()}
    return raw, at


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    n = len(seeds)
    with Pool(jobs) as pool:
        raw, at = places(pool, seeds, topology)
        if not at or not two.held_out(raw)["usable"]:
            return raw
        todo = [(s, j, topology, raw["owner"], at) for j in JOBS for s in seeds]
        got = pool.map(life, todo, chunksize=1)
    # teaching, life, field, read, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    raw["events"] = np.asfortranarray(np.concatenate(rows).astype(np.uint8))
    for j, job in enumerate(JOBS):
        raw[f"rang_{j}"] = np.array([g[1] for g in got[j * n : (j + 1) * n]]).astype(np.float32)
        assert raw[f"rang_{j}"].shape[1] == len(fields_of(job[0]))
    return raw


# ---------------------------------------------------------------- reading the result


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    who, ev = out["place_assembly"], raw["events"].astype(int)
    got: dict[str, list[np.ndarray]] = {}
    for j, (task, pair) in enumerate(JOBS):
        ways = base.orders(task or "shared", pair)
        for a, name in enumerate(fields_of(task)):
            mine = ev[(ev[:, 0] == j) & (ev[:, 2] == a)]
            on = np.zeros((len(READS), 2, len(raw["seeds"])))  # read, own / other end, life
            rest = np.zeros((2, len(raw["seeds"])))
            for k, (i, poke) in enumerate(READS):
                lo, hi = crossing.WINDOW.get(poke, crossing.WINDOW["start"])
                x = mine[(mine[:, 3] == k) & (mine[:, 5] >= lo) & (mine[:, 5] < hi)]
                for e, end in enumerate((ways[i][-1], ways[1 - i][-1])):
                    hit = np.unique(x[x[:, 6] == who[end]][:, [1, 4]], axis=0)
                    share = np.bincount(hit[:, 0], minlength=on.shape[2]) / order.BRANCHES
                    if poke == "none":
                        rest[e] = share
                    else:
                        on[k, e] = share
            for k, (i, poke) in enumerate(READS):
                if poke == "none":
                    continue
                own, other = on[k]
                values = {"own": own, "other": other, "lead": own - other}
                values |= {
                    f"rang_{s}": raw[f"rang_{j}"][:, a, k, w]
                    for s, w in (("own", i), ("other", 1 - i))
                }
                for q, v in values.items():
                    got.setdefault(f"{q}_{poke}_{name}", []).append(v)
                if poke == "both":
                    got.setdefault(f"way{i}_{name}", []).append(own - other)
                    got.setdefault(f"gain_{name}", []).append(own - rest[i])
            got.setdefault(f"rest_{name}", []).append(rest.mean(0))
    out |= {k: boot(np.mean(v, 0)) for k, v in got.items()}
    for name in FIELDS:
        out[f"passes_{name}"] = bool(
            out[f"lead_both_{name}"][1] > 0
            and out[f"gain_{name}"][1] > 0
            and min(out[f"way{i}_{name}"][0] for i in (0, 1)) > 0
        )
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: amount.interval(col(k), LEVEL) for k, v in rows[0].items() if isinstance(v, list)}
    out |= {f"passes_{f}": int(col(f"passes_{f}").sum()) for f in FIELDS}
    for poke in ("both", "start"):
        lead = {f.split("_")[0]: col(f"lead_{poke}_{f}") for f in FIELDS[: len(ADDED)]}
        lead |= {"bare": col(f"lead_{poke}_bare_shared")}
        lead |= {"separate": col(f"lead_{poke}_taught_separate")}
        for other in (*ADDED[:1], *ADDED[2:], "bare", "separate"):
            diff = lead["pair"] - lead[other]
            out[f"pair_minus_{other}_{poke}"] = amount.interval(diff, LEVEL)
    more, tell = out["pair_minus_taught_both"][1] > 0, out["pair_minus_now_both"][1] > 0
    apart = out["lead_both_pair_shared"][1] > 0 and out["passes_pair_shared"] >= 0.75 * len(rows)
    return out | {"verdict": {"parts_more": more, "by_the_way_in": tell, "told_apart": bool(apart)}}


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
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/shared-middle/code/given.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "level": LEVEL}
    config |= {"size": SIZE, "ear": EAR, "out": OUT, "near_ms": NEAR_MS}
    config |= {"cycles": two.CYCLES, "gap_ms": base.GAP, "window_ms": crossing.WINDOW}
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
        raw = collect(seeds, a.topology, a.jobs)
        np.savez_compressed(a.out / "raw.npz", **raw)
        summary = summarise(raw, a.topology)
        config |= {"topology": a.topology, "branches": order.BRANCHES}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    base.record(a.out, summary, extra | {"seeds": seeds, "config": config})
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
