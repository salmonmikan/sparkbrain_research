"""Cells for "came from there, and now here", got while being taught: do the ways part?

    python research/shared-middle/code/made.py --out DIR --topology 1440
    python research/shared-middle/code/made.py --out DIR --check       # recompute from raw
    python research/shared-middle/code/made.py --out DIR --across ROOT # all wirings in ROOT

A -> M -> B and C -> M -> D are taught as in crossing.py, in four ways (pairs.py):

  none  nothing is added: rule ``two`` of assembly-chain
  pair  when two stimuli come one after the other and no set hears it, idle cells drawn by lot
        begin to hear both, and pass on to what the next stimulus fires
  now   the same recruiting, but the ears hear only the later stimulus
  placed  the cells of given.py ("pair" there), put in before the teaching and learning along

In the first three nobody says which places or orders there are. Read by poking the start and,
40 ms later, the middle ("both"), the same with these cells silenced ("off"), or the start alone.
Lines: ../notes/exp3_plan_20261231.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import base  # first: it puts the shared code on the path

# isort: split
import amount
import crossing
import given
import numpy as np
import order
import pairs
import two

FIRST, NEEDED, SEEDS = 1440, 32, (9860, 9866)
KINDS = ("none", "pair", "now", "placed")
JOBS = [(k, p) for k in KINDS for p in two.PAIRS]
POKES = ("start", "both", "off")
READS = [(i, poke) for i in (0, 1) for poke in POKES] + [(0, "none")]
JUDGED = ("pair_none", "pair_now", "placed_none")
LEVEL = 1 - 0.05 / len(JUDGED)
RANG_MS = (0, 25)  # after the last poke, when a set may fire


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Onsets (read, branch, ms, Assembly), and per recruited set: the way it was recruited on,
    which step of that way (1 the middle, 2 the end; -1: anything else), and the share of its cells
    that fired after each way in ("both")."""
    seed, (kind, pair), topology, owner, at = args
    ways = base.orders("shared", pair)
    taught = [base.stroke("".join(w), at) for w in ways]
    rule = pairs.Pairs(kind)
    idle = given.idle_cells(order.Field(base.PHYSICS, 0, 1, topology), at)
    drawn = np.random.default_rng(6_000_000 + seed).permutation(idle)[: 2 * rule.size]
    rows = given.wires("pair", drawn.reshape(2, -1), ways, at)
    learned, new, cells, whence = pairs.teach(
        seed, topology, [taught[k] for k in base.turns(seed)], rule, rows
    )
    f = pairs.reader(3_000_000 + seed, topology, learned, new, cells, order.BRANCHES)
    quiet = f.without(cells.ravel())
    todo = [
        (crossing.schedule("both" if p == "off" else p, ways[i], at), quiet if p == "off" else None)
        for i, p in READS
    ]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    rows, rang = [], np.zeros((len(cells), 2))
    for b, row in enumerate(f.read(todo)):
        for k, (t, u) in enumerate(row):
            who, ms = np.nonzero(base.onsets(t, u, groups, base.RUN_MS))
            rows.append(np.stack([np.full(len(ms), x) for x in (k, b)] + [ms, who], 1))
            if READS[k][1] == "both":
                on = base.fired(t, u, base.GAP + RANG_MS[0], base.GAP + RANG_MS[1])
                rang[:, READS[k][0]] += on[cells].mean(1) / order.BRANCHES
    return np.concatenate(rows), np.column_stack([origin(whence, ways, at), rang])


def origin(whence: np.ndarray, ways: Any, at: dict[str, int]) -> np.ndarray:
    """(way, step) of each set; way -1 where both ways hold these two places, or none does."""
    place = {r: p for p in ways[0] + ways[1] for r in range(at[p], at[p] + two.SIZE)}
    out = []
    for before, now in whence:
        step = (place.get(int(before)), place.get(int(now)))
        hits = [(i, k) for i, w in enumerate(ways) for k in (1, 2) if step == (w[k - 1], w[k])]
        out.append(hits[0] if len(hits) == 1 else (-1, -1))
    return np.array(out, float).reshape(-1, 2)


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    n = len(seeds)
    with Pool(jobs) as pool:
        raw, at = given.places(pool, seeds, topology)
        if not at or not two.held_out(raw)["usable"]:
            return raw
        todo = [(s, j, topology, raw["owner"], at) for j in JOBS for s in seeds]
        got = pool.map(life, todo, chunksize=1)
    # rule and pairing, life, read, branch, ms, Assembly
    rows = [np.insert(np.insert(g[0], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    raw["events"] = np.asfortranarray(np.concatenate(rows).astype(np.uint8))
    # rule and pairing, life, way, step, fired after way 0, after way 1
    sets = [np.insert(np.insert(g[1], 0, i % n, 1), 0, i // n, 1) for i, g in enumerate(got)]
    raw["sets"] = np.concatenate(sets).astype(np.float32)
    return raw


# ---------------------------------------------------------------- reading the result


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw)
    if not out["usable"]:
        return out
    who, ev, n = out["place_assembly"], raw["events"].astype(int), len(raw["seeds"])
    got: dict[str, list[np.ndarray]] = {}
    for j, (kind, pair) in enumerate(JOBS):
        ways, mine = base.orders("shared", pair), ev[ev[:, 0] == j]
        on = np.zeros((len(READS), 2, n))  # read, own / other end, life
        for k, (i, poke) in enumerate(READS):
            lo, hi = crossing.WINDOW["both" if poke in ("both", "off") else "start"]
            x = mine[(mine[:, 2] == k) & (mine[:, 4] >= lo) & (mine[:, 4] < hi)]
            for e, end in enumerate((ways[i][-1], ways[1 - i][-1])):
                hit = np.unique(x[x[:, 5] == who[end]][:, [1, 3]], axis=0)
                on[k, e] = np.bincount(hit[:, 0], minlength=n) / order.BRANCHES
        rest = on[-1]
        got.setdefault(f"rest_{kind}", []).append(rest.mean(0))
        for k, (i, poke) in enumerate(READS[:-1]):
            values = {"own": on[k, 0], "other": on[k, 1], "lead": on[k, 0] - on[k, 1]}
            for q, v in values.items():
                got.setdefault(f"{q}_{poke}_{kind}", []).append(v)
            if poke == "both":
                got.setdefault(f"way{i}_{kind}", []).append(on[k, 0] - on[k, 1])
                got.setdefault(f"gain_{kind}", []).append(on[k, 0] - rest[i])
        s = raw["sets"][raw["sets"][:, 0] == j]
        got.setdefault(f"sets_{kind}", []).append(np.bincount(s[:, 1].astype(int), minlength=n))
        first = s[s[:, 3] == 1]  # recruited at the middle, so they can tell where it came from
        held = [np.isin(np.arange(n), first[first[:, 2] == i][:, 1]) for i in (0, 1)]
        got.setdefault(f"complete_{kind}", []).append((held[0] & held[1]).astype(float))
        if len(first):
            way = first[:, 2].astype(int)
            at = np.arange(len(first))
            out[f"set_own_{kind}_{pair}"] = round(float(first[at, 4 + way].mean()), 4)
            out[f"set_other_{kind}_{pair}"] = round(float(first[at, 5 - way].mean()), 4)
    out |= {k: boot(np.mean(v, 0)) for k, v in got.items()}
    for kind in KINDS:
        out[f"passes_{kind}"] = bool(
            out[f"lead_both_{kind}"][1] > 0
            and out[f"gain_{kind}"][1] > 0
            and min(out[f"way{i}_{kind}"][0] for i in (0, 1)) > 0
        )
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: amount.interval(col(k), LEVEL) for k, v in rows[0].items() if isinstance(v, list)}
    for kind in KINDS[1:]:
        for q in ("own", "other"):
            keys = [f"set_{q}_{kind}_{p}" for p in two.PAIRS]
            has = [[r[k] for k in keys if k in r] for r in rows]
            values = np.array([np.mean(h) for h in has if h])
            out[f"set_{q}_{kind}"] = amount.interval(values, LEVEL)
    out |= {f"passes_{k}": int(col(f"passes_{k}").sum()) for k in KINDS}
    for poke in POKES:
        for other in ("none", "now"):
            diff = col(f"lead_{poke}_pair") - col(f"lead_{poke}_{other}")
            out[f"pair_minus_{other}_{poke}"] = amount.interval(diff, LEVEL)
    for a, b in (("now", "none"), ("placed", "none"), ("pair", "placed")):
        diff = col(f"lead_both_{a}") - col(f"lead_both_{b}")
        out[f"{a}_minus_{b}_both"] = amount.interval(diff, LEVEL)
    for kind in KINDS[1:]:
        diff = col(f"lead_both_{kind}") - col(f"lead_off_{kind}")
        out[f"carried_{kind}"] = amount.interval(diff, LEVEL)
    more, tell = out["pair_minus_none_both"][1] > 0, out["pair_minus_now_both"][1] > 0
    lasts = out["placed_minus_none_both"][1] > 0
    return out | {"verdict": {"parts_more": more, "by_the_way_in": tell, "placed_lasts": lasts}}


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
    command = f"python research/shared-middle/code/{Path(sys.argv[0]).name} --out {shown(a.out)}"
    rule = pairs.Pairs()
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "level": LEVEL}
    config |= {"rule": vars(rule), "cycles": two.CYCLES, "gap_ms": base.GAP}
    config |= {"window_ms": crossing.WINDOW, "rang_ms": RANG_MS}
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
