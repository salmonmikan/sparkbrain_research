"""Experiment 1: two memories taught apart. Does the first call up the second with no stimulus?

    python research/memory-to-memory/code/calls.py --out DIR --topology 16100
    python research/memory-to-memory/code/calls.py --out DIR --check       # recompute from raw
    python research/memory-to-memory/code/calls.py --out DIR --across ROOT # all wirings in ROOT

Memory 1 is A -> M (and C -> N), memory 2 is M -> B (and N -> D). Nobody ever shows A and then B.
Then only A is poked. What counts is how often B comes on minus how often D does ("lead"); the
ends are taught both ways round, so where the places lie cancels out.

  turns       a quarter of memory 1, a quarter of memory 2, and so on
  turns_back  the same, with memory 2 turned round (B -> M)
  pieces      all of memory 1, then all of memory 2
  backward    the same, with memory 2 turned round
  whole       A -> M -> B in one go, for reference

Each is read as it is, with the middle silenced (``cut``), with the middle of the other way
silenced (``elsewhere``), and with the middle poked. Lines: ../notes/exp1_plan_20270101.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import linking  # first: it puts the shared code on the path

# isort: split
import amount
import base
import given
import numpy as np
import order
import two

FIRST, NEEDED, SEEDS = 16100, 32, (9910, 9916)
ARMS = ("turns", "turns_back", "pieces", "backward", "whole")
READS = ("none", "start", "cut", "elsewhere", "mid")
WHAT = ("own", "other", "middle")
WINDOW, NEVER = linking.WINDOW, 255
JUDGED = ("turns_call", "by_direction", "through_middle", "pieces_call", "turns_help")
LEVEL = 1 - 0.05 / len(JUDGED)
JOBS = [(arm, pair) for arm in ARMS for pair in two.PAIRS]


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, int]:
    """When (ms after the poke, in the window) own end, other end and middle first came on:
    (way, read, branch, which). And how many connections grew."""
    seed, (arm, pair), topology, owner, at, who = args
    ways = base.orders("separate", pair)
    taught = [base.stroke(x, at) for x in linking.lessons(arm, pair, seed)]
    learned, new = base.teach(seed, topology, taught)
    f = base.Reader(3_000_000 + seed, topology, learned, new, order.BRANCHES)
    todo = []
    for w, x in zip(ways, ways[::-1], strict=True):
        start = base.stroke(w[0], at)
        todo += [(None, None), (start, None), (start, f.without(base.zone(at[w[1]])))]
        todo += [(start, f.without(base.zone(at[x[1]]))), (base.stroke(w[1], at), None)]
    groups = [np.flatnonzero(owner == j) for j in range(owner.max() + 1)]
    out = np.full((2, len(READS), order.BRANCHES, len(WHAT)), NEVER, np.uint8)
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
        raw, at = given.places(pool, seeds, topology)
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


def summarise(raw: dict[str, Any], topology: int, arms: tuple[str, ...] = ARMS) -> dict[str, Any]:
    boot = order.exp1.boot
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= two.held_out(raw) if "before_events" in raw else {"usable": False}
    if not out["usable"]:
        return out
    on = raw["first"] != NEVER
    share = on.mean(5).mean((1, 3))  # arm, life, read, which
    for a, arm in enumerate(arms):
        for r, read in enumerate(READS):
            own, other, mid = share[a, :, r].T
            out[f"own_{arm}_{read}"], out[f"other_{arm}_{read}"] = boot(own), boot(other)
            out[f"middle_{arm}_{read}"], out[f"lead_{arm}_{read}"] = boot(mid), boot(own - other)
        x = raw["first"][a, :, :, :, READS.index("start")].astype(int)
        own, mid = x[..., 0], x[..., 2]  # of the trials in which the own end came on
        out[f"middle_first_{arm}"] = round(float((mid < own)[own != NEVER].mean()), 4)
        out[f"new_{arm}"] = round(float(raw["new"][a].mean()), 1)
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(k: str) -> np.ndarray:
        return np.array([r[k][0] if isinstance(r[k], list) else r[k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    out |= {k: mean(col(k)) for k, v in rows[0].items() if isinstance(v, list)}
    for arm in ARMS:
        out[f"above_zero_{arm}"] = int((col(f"lead_{arm}_start") > 0).sum())
        out[f"middle_first_{arm}"] = round(float(col(f"middle_first_{arm}").mean()), 4)
        out[f"new_{arm}"] = round(float(col(f"new_{arm}").mean()), 1)
        out[f"through_{arm}"] = mean(col(f"lead_{arm}_elsewhere") - col(f"lead_{arm}_cut"))
        out[f"cut_costs_{arm}"] = mean(col(f"lead_{arm}_start") - col(f"lead_{arm}_cut"))
    lead = {arm: col(f"lead_{arm}_start") for arm in ARMS}
    for a, b in (
        ("turns", "turns_back"),
        ("pieces", "backward"),
        ("turns", "pieces"),
        ("whole", "turns"),
    ):
        out[f"{a}_minus_{b}"] = mean(lead[a] - lead[b])
    enough = out["above_zero_turns"] >= 0.75 * len(rows)
    return out | {
        "verdict": {
            "turns_call": bool(out["lead_turns_start"][1] > 0 and enough),
            "by_direction": bool(out["turns_minus_turns_back"][1] > 0),
            "through_middle": bool(min(out["through_turns"][1], out["cut_costs_turns"][1]) > 0),
            "pieces_call": bool(out["pieces_minus_backward"][1] > 0),
            "turns_help": bool(out["turns_minus_pieces"][1] > 0),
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
    command = f"python research/memory-to-memory/code/calls.py --out {shown(a.out)}"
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
