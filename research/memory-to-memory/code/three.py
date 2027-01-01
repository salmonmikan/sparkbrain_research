"""Experiment 3: three memories taught apart. Does the first reach the end of the third?

    python research/memory-to-memory/code/three.py --out DIR --topology 16320
    python research/memory-to-memory/code/three.py --out DIR --check       # recompute from raw
    python research/memory-to-memory/code/three.py --out DIR --across ROOT # all wirings in ROOT

Memory 1 is A -> M, memory 2 M -> B, memory 3 B -> E (the other way: C -> N, N -> D, D -> F; the
last ends E and F are taught both ways round). They are taught in turns. Then only A is poked.

  turns  the three memories
  back   the same, with memory 3 turned round (E -> B)
  gap    the same, with memory 2 turned round (B -> M)
  whole  A -> M -> B -> E in one go, for reference

Each is read as it is, with the first or the second middle silenced (``cut_``), with the same middle
of the other way silenced (``else_``), and with each middle poked. Lines:
../notes/exp3_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import chain  # first: it puts the shared code on the path

# isort: split
import amount
import base
import given
import numpy as np
import order
import two

FIRST, NEEDED, SEEDS = 16320, 64, (9930, 9936)
ARMS = ("turns", "back", "gap", "whole")
READS = ("none", "start", "cut_first", "else_first", "cut_second", "else_second")
READS += ("second", "third")
WHAT = ("own", "other", "first", "second")
WINDOW, NEVER = chain.WINDOW, 255
JUDGED = ("reaches", "by_direction", "through_first", "through_second")
LEVEL = 1 - 0.05 / len(JUDGED)
JOBS = [(arm, pair) for arm in ARMS for pair in chain.PAIRS]


def held_out(raw: dict[str, Any]) -> dict[str, Any]:
    """As ``two.held_out``, for eight places."""
    if "before_events" not in raw:
        return {"usable": False}
    n = len(chain.NAMES)
    on = two.came_on(raw["before_events"], 0, n + 1, raw)
    share = on[..., : order.DIRECT_MS].any(-1).mean((0, 2))
    who, c = two.clear(share[1:] - share[0])
    return {
        "usable": bool(len(set(who)) == n and c.min() >= order.CLEAR),
        "at": dict(zip(chain.NAMES, raw["at"].tolist(), strict=True)),
        "place_assembly": dict(zip(chain.NAMES, who.tolist(), strict=True)),
        "clear": round(float(c.min()), 4),
    }


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, int]:
    """When (ms after the poke, in the window) own last end, other last end and the two middles
    first came on: (way, read, branch, which). And how many connections grew."""
    seed, (arm, pair), topology, owner, at, who = args
    ways = chain.ways(pair)
    taught = [base.stroke(x, at) for x in chain.lessons(arm, pair, seed)]
    learned, new = base.teach(seed, topology, taught)
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w, x in zip(ways, ways[::-1], strict=True):
        start = base.stroke(w[0], at)
        todo += [(None, None), (start, None)]
        todo += [(start, f.without(base.zone(at[y[k]]))) for k in (1, 2) for y in (w, x)]
        todo += [(base.stroke(p, at), None) for p in w[1:3]]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.full((2, len(READS), order.BRANCHES, len(WHAT)), NEVER, np.uint8)
    for b, row in enumerate(f.read(todo)):
        for k, (t, u) in enumerate(row):
            i, r = divmod(k, len(READS))
            on = base.onsets(t, u, groups, WINDOW[1])[:, slice(*WINDOW)]
            w, x = ways[i], ways[1 - i]
            for j, name in enumerate((w[3], x[3], w[1], w[2])):
                y = on[who[name]]
                if y.any():
                    out[i, r, b, j] = WINDOW[0] + int(y.argmax())
    return out, len(new)


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    with Pool(jobs) as pool:
        raw, at = given.places(pool, seeds, topology, chain.choose)
        held = held_out(raw)
        if not held["usable"]:
            return raw
        who = held["place_assembly"]
        todo = [(s, job, topology, raw["owner"], at, who) for job in JOBS for s in seeds]
        got = pool.map(life, todo, chunksize=1)
    shape = (len(ARMS), len(chain.PAIRS), len(seeds))
    raw["first"] = np.array([g[0] for g in got]).reshape(*shape, *got[0][0].shape)
    raw["new"] = np.array([g[1] for g in got], np.int32).reshape(shape)
    return raw


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= held_out(raw)
    if not out["usable"]:
        return out
    share = (raw["first"] != NEVER).mean(5).mean((1, 3))  # arm, life, read, which
    for a, arm in enumerate(ARMS):
        for r, read in enumerate(READS):
            x = dict(zip(WHAT, share[a, :, r].T, strict=True))
            x["lead"] = x["own"] - x["other"]
            out |= {f"{k}_{arm}_{read}": boot(v) for k, v in x.items()}
        out[f"new_{arm}"] = round(float(raw["new"][a].mean()), 1)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    lead = {(a, r): col(f"lead_{a}_{r}") for a in ARMS for r in READS}
    for arm in ARMS:
        out[f"above_zero_{arm}"] = int((lead[arm, "start"] > 0).sum())
        out[f"new_{arm}"] = round(float(col(f"new_{arm}").mean()), 1)
        for m in ("first", "second"):
            cut = lead[arm, f"cut_{m}"]
            out[f"{m}_costs_{arm}"] = mean(lead[arm, "start"] - cut)
            out[f"through_{m}_{arm}"] = mean(lead[arm, f"else_{m}"] - cut)
    for a, b in (("turns", "back"), ("turns", "gap"), ("whole", "turns")):
        out[f"{a}_minus_{b}"] = mean(lead[a, "start"] - lead[b, "start"])
    out["second_minus_start"] = mean(lead["turns", "second"] - lead["turns", "start"])
    out["third_minus_second"] = mean(lead["turns", "third"] - lead["turns", "second"])

    def through(m: str) -> bool:
        return bool(min(out[f"{m}_costs_turns"][1], out[f"through_{m}_turns"][1]) > 0)

    enough = out["above_zero_turns"] >= 0.75 * len(rows)
    return out | {
        "verdict": {
            "reaches": bool(out["lead_turns_start"][1] > 0 and enough),
            "by_direction": bool(min(out["turns_minus_back"][1], out["turns_minus_gap"][1]) > 0),
            "through_first": through("first"),
            "through_second": through("second"),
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
    shown, seeds = order.exp1.shown, list(range(*a.seeds))
    command = f"python research/memory-to-memory/code/three.py --out {shown(a.out)}"
    config: dict[str, Any] = {"width": two.WIDTH, "inhibition": two.INHIBITION, "level": LEVEL}
    config |= {"cycles": two.CYCLES, "gap_ms": base.GAP, "window_ms": WINDOW, "arms": ARMS}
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
    extra |= {"theme": "memory-to-memory", "seeds": seeds, "config": config}
    order.record(a.out, summary, extra)
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
