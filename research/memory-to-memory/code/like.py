"""Experiment 2: does memory 1 call up memory 2 when its end is only like the cue of memory 2?

    python research/memory-to-memory/code/like.py --out DIR --topology 16200
    python research/memory-to-memory/code/like.py --out DIR --check       # recompute from raw
    python research/memory-to-memory/code/like.py --out DIR --across ROOT # all wirings in ROOT

As in experiment 1, taught in turns, but memory 2 starts from a place m that shares only some of
M's four receptors: A -> M and m -> B (C -> N and n -> D). Then only A is poked.

  same       m is M
  near       m shares 3 of the 4 receptors
  near_back  the same, with memory 2 turned round (B -> m)
  half       m shares 2
  apart      m shares none

Each is read as it is, with M and m silenced (``cut``), with N and n silenced (``elsewhere``), and
with m poked (``mid``). Lines: ../notes/exp2_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import alike  # first: it puts the shared code on the path

# isort: split
import amount
import base
import calls
import given
import numpy as np
import order
import two

FIRST, NEEDED, SEEDS = 16200, 48, (9920, 9926)
BY = {"same": 0, "near": 1, "near_back": 1, "half": 2, "apart": 4}
ARMS = tuple(BY)
READS, WINDOW, NEVER = calls.READS, calls.WINDOW, calls.NEVER
JUDGED = ("near_call", "by_direction", "through_middle", "half_call", "by_likeness")
LEVEL = 1 - 0.05 / len(JUDGED)
JOBS = [(arm, pair) for arm in ARMS for pair in two.PAIRS]
DRAWS, TRIED = 1_000_000, 2_000


def choose(share: np.ndarray, topology: int) -> dict[str, int]:
    """As ``two.choose``, but only among sets with room for the full shift."""
    over = share[1:] - share[0]
    rng = np.random.default_rng(topology)
    n, last = len(two.NAMES), len(over) - 1
    gaps = two.APART * np.arange(n)
    at = np.sort(rng.integers(0, last + 1 - gaps[-1], (DRAWS, n)), 1) + gaps
    at = rng.permuted(at, axis=1)
    col = {k: at[:, i] for i, k in enumerate(two.NAMES)}
    near = np.all([abs(col[a] - col[b]) <= two.FAR for a, b in two.STEPS], 0)
    best, out, tried = 0.0, {}, 0
    sets = np.unique(at[near], axis=0)
    for x in rng.permutation(sets):
        places = dict(zip(two.NAMES, x.tolist(), strict=True))
        if alike.room(places) < alike.ROOM:
            continue
        who, c = two.clear(over[x])
        if len(set(who)) == n and c.min() > best:
            best, out = float(c.min()), places
        tried += 1
        if tried == TRIED:
            break
    return out


def lessons(arm: str, pair: str, seed: int) -> list[str]:
    taught = alike.lessons(pair, seed)
    return [x[::-1] if arm == "near_back" and x[0] in "mn" else x for x in taught]


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, int]:
    """As ``calls.life``: when own end, other end and M first came on."""
    seed, (arm, pair), topology, owner, old, who = args
    at, ways = alike.shifted(old, BY[arm]), base.orders("separate", pair)
    learned, new = base.teach(
        seed, topology, [base.stroke(x, at) for x in lessons(arm, pair, seed)]
    )
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)

    def without(p: str) -> Any:
        return f.without(np.union1d(base.zone(at[p]), base.zone(at[p.lower()])))

    todo = []
    for w, x in zip(ways, ways[::-1], strict=True):
        start = base.stroke(w[0], at)
        todo += [(None, None), (start, None), (start, without(w[1])), (start, without(x[1]))]
        todo += [(base.stroke(w[1].lower(), at), None)]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.full((2, len(READS), order.BRANCHES, len(calls.WHAT)), NEVER, np.uint8)
    for b, row in enumerate(f.read(todo)):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = base.onsets(t, u, groups, base.RUN_MS)[:, slice(*WINDOW)]
            for j, name in enumerate((ways[i][2], ways[1 - i][2], ways[i][1])):
                x = on[who[name]]
                if x.any():
                    out[i, r, b, j] = WINDOW[0] + int(x.argmax())
    return out, len(new)


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    with Pool(jobs) as pool:
        raw, at = given.places(pool, seeds, topology, choose)
        held = two.held_out(raw) if at else {"usable": False}
        if not held["usable"]:
            return raw
        who = held["place_assembly"]
        todo = [(s, job, topology, raw["owner"], at, who) for job in JOBS for s in seeds]
        got = pool.map(life, todo, chunksize=1)
    shape = (len(ARMS), len(two.PAIRS), len(seeds))
    raw["first"] = np.array([g[0] for g in got]).reshape(*shape, *got[0][0].shape)
    raw["new"] = np.array([g[1] for g in got], np.int32).reshape(shape)
    return raw


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    for arm in ARMS:
        out[f"above_zero_{arm}"] = int((col(f"lead_{arm}_start") > 0).sum())
        out[f"new_{arm}"] = round(float(col(f"new_{arm}").mean()), 1)
        out[f"through_{arm}"] = mean(col(f"lead_{arm}_elsewhere") - col(f"lead_{arm}_cut"))
        out[f"cut_costs_{arm}"] = mean(col(f"lead_{arm}_start") - col(f"lead_{arm}_cut"))
    lead = {arm: col(f"lead_{arm}_start") for arm in ARMS}
    for a, b in (
        ("near", "near_back"),
        ("near", "apart"),
        ("half", "apart"),
        ("same", "near"),
        ("near", "half"),
    ):
        out[f"{a}_minus_{b}"] = mean(lead[a] - lead[b])
    enough = out["above_zero_near"] >= 0.75 * len(rows)
    return out | {
        "verdict": {
            "near_call": bool(out["lead_near_start"][1] > 0 and enough),
            "by_direction": bool(out["near_minus_near_back"][1] > 0),
            "through_middle": bool(min(out["through_near"][1], out["cut_costs_near"][1]) > 0),
            "half_call": bool(out["lead_half_start"][1] > 0),
            "by_likeness": bool(out["near_minus_apart"][1] > 0),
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
            again = json.loads(json.dumps(calls.summarise(dict(z), old["topology"], ARMS)))
        if again != old:
            raise SystemExit(f"{a.out}/summary.json does not match raw.npz")
        print("summary.json matches raw.npz")
        return
    a.out.mkdir(parents=True, exist_ok=True)
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/memory-to-memory/code/like.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "level": LEVEL}
    config |= {"cycles": two.CYCLES, "gap_ms": base.GAP, "window_ms": WINDOW, "shifted_by": BY}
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
        summary = calls.summarise(raw, a.topology, ARMS)
        config |= {"topology": a.topology, "branches": order.BRANCHES, "room": alike.ROOM}
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    extra |= {"theme": "memory-to-memory", "seeds": seeds, "config": config}
    order.record(a.out, summary, extra)
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
