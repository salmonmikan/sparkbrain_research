"""Experiment 1: if the small fields of rival places quiet one another, does one place come alone?

    python research/linked-fields/code/exp1.py --out DIR --topology 16600
    python research/linked-fields/code/exp1.py --out DIR --check        # recompute from raw
    python research/linked-fields/code/exp1.py --out DIR --across ROOT  # all wirings in ROOT

Wirings nobody has used. Three memories taught apart, in turns, as in memory-to-memory, experiment
3; only A is poked. Four fields that differ in who quiets whom (alone.py), while teaching and while
reading: one, weak, foe4, odd4. Lines: ../notes/exp1_plan_20270102.md.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import alone  # first: it puts the shared code on the path

# isort: split
import amount
import base
import chain
import given
import numpy as np
import order
import three
import where

FIRST, NEEDED, SEEDS = 16600, 64, (9940, 9946)
ARMS = ("one", "weak", "foe4", "odd4")
CASES = {
    "right": "M_right",
    "wrong": "M_wrong",
    "both": "M_both",
    "nothing": "M_neither",
    "no_first": "no_M",
}
MEASURES = (*CASES, "lead", "own", "other", "first")
LINES = ("narrows", "by_rival", "not_just_weaker", "reaches")
LEVEL = 1 - 0.05 / len(LINES)


def collect(seeds: list[int], topology: int, jobs: int) -> dict[str, Any]:
    """Teaches only if fresh seeds, before learning, confirm that the chosen places differ."""
    with Pool(jobs) as pool:
        raw, at = given.places(pool, seeds, topology, chain.choose)
        held = three.held_out(raw)
        if not held["usable"]:
            return raw
        who = held["place_assembly"]
        todo = [
            (s, arm, x, topology, raw["owner"], at, who)
            for arm in ARMS
            for x in chain.PAIRS
            for s in seeds
        ]
        got = pool.map(alone.life, todo, chunksize=1)
    shape = (len(ARMS), len(chain.PAIRS), len(seeds))
    raw["first"] = np.array([g[0] for g in got]).reshape(*shape, *got[0][0].shape)
    raw["rate"], raw["new"] = (np.array([g[k] for g in got]).reshape(shape) for k in (1, 2))
    return raw


def measure(first: np.ndarray, read: str = "start") -> dict[str, float]:
    """One field of one wiring, from (pair, life, poke, branch, place, 2): shares of the reads."""
    got = np.array([[alone.after(y, p, read) for y in first[k]] for k, p in enumerate(chain.PAIRS)])
    part = where.cases(got)
    out = {k: float(part[c].mean()) for k, c in CASES.items()}
    own, other, m = (float(got[..., j].mean()) for j in range(3))
    return out | {"lead": own - other, "own": own, "other": other, "first": m}


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    out: dict[str, Any] = {"topology": topology, "assemblies": int(raw["owner"].max()) + 1}
    out |= three.held_out(raw)
    if not out["usable"]:
        return out
    for i, arm in enumerate(ARMS):
        out[arm] = {k: round(v, 6) for k, v in measure(raw["first"][i]).items()}
        out[arm]["unpoked"] = round(measure(raw["first"][i], "none")["own"], 6)
        out[arm] |= {k: round(float(raw[k][i].mean()), 3) for k in ("rate", "new")}
    return out


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def col(arm: str, k: str) -> np.ndarray:
        return np.array([r[arm][k] for r in rows], float)

    def mean(x: np.ndarray) -> list[float]:
        return amount.interval(x, LEVEL)

    out: dict[str, Any] = {"wirings": len(rows)}
    for arm in ARMS:
        out[arm] = {k: mean(col(arm, k)) for k in (*MEASURES, "unpoked", "rate", "new")}
        out[arm]["above_zero"] = int((col(arm, "lead") > 0).sum())
    for arm in ("one", "weak", "odd4"):
        d = {k: col("foe4", k) - col(arm, k) for k in MEASURES}
        out[f"foe4_minus_{arm}"] = {k: mean(x) for k, x in d.items()}
        out[f"foe4_minus_{arm}"]["right_above_zero"] = int((d["right"] > 0).sum())
    low = {arm: out[f"foe4_minus_{arm}"]["right"][1] > 0 for arm in ("one", "odd4", "weak")}
    enough = out["foe4"]["above_zero"] >= 0.75 * len(rows)
    # the same numbers once more by a flat name, so that result.json carries them (claims.toml)
    nested = [(g, d) for g, d in out.items() if isinstance(d, dict)]
    out |= {f"{k}_{g}": v for g, d in nested for k, v in d.items()}
    return out | {
        "verdict": {
            "narrows": low["one"],
            "by_rival": low["odd4"],
            "not_just_weaker": low["weak"],
            "reaches": bool(out["foe4"]["lead"][1] > 0 and enough),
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
    command = f"python research/linked-fields/code/exp1.py --out {shown(a.out)}"
    config: dict[str, Any] = {"level": LEVEL, "window_ms": chain.WINDOW, "gap_ms": base.GAP}
    config |= {"arms": ARMS, "branches": order.BRANCHES}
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
        config["topology"] = a.topology
        extra = {
            "command": f"{command} --topology {a.topology} --seeds {a.seeds[0]} {a.seeds[1]}",
            "raw": [f"{shown(a.out)}/raw.npz"],
        }
    extra |= {"theme": "linked-fields", "seeds": seeds, "config": config}
    order.record(a.out, summary, extra)
    print(json.dumps({"usable": summary.get("usable"), **summary.get("verdict", {})}))


if __name__ == "__main__":
    main()
