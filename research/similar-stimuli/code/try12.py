"""A try, not an experiment: does giving less back to entries that misled keep the rare one clear?

Same lives as exp11.py. No lines were set before; the main run was not done (see the note).
"""

from __future__ import annotations

import argparse
import gzip
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import exp9
import exp11
import proven
from blame import Blame, Blaming

# isort: split
import numpy as np
from exp1 import RULE, load, write_result
from exp3 import ALIKE
from gather import Gather
from second import Second

BLAMES = {"blame": Blame(), "blame2": Blame(keep=0.95, half=0.25)}
CELLS = {
    "often": ("cap", "shift", "blame", "blame2", "open"),
    "rare": ("cap", "blame", "blame2"),
    "none": ("cap", "blame", "blame2"),
}
SHOW = ("rare_clean_right_late", "rare_clean_near_late", "rare_clean_gap_late",
        "often_clean_right_late", "often_clean_near_late", "rare_sure_right_late",
        "rare_sure_near_late", "often_kept_shared", "often_kept_alone")  # fmt: skip
plain = exp11.build


def build(seed: int, arm: str, total: int, top: int) -> Any:
    if arm not in BLAMES:
        return plain(seed, arm, total, top)
    narrow, prove = exp9.ARMS["cap"]
    return Blaming(seed, *ALIKE, narrow, Gather(), Second(), prove, RULE, total, top,
                   blame=BLAMES[arm])  # fmt: skip


exp11.build = build


def summed(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean and 1.96 standard errors over lives; then against cap, life by life."""
    cell: dict[str, dict[int, dict[str, float]]] = {}
    for r in rows:
        cell.setdefault(f"{r['arm']}_{r['mates']}", {})[r["seed"]] = exp11.measure(r)
    out: dict[str, Any] = {}

    def put(name: str, k: str, v: list[float]) -> None:
        half = 1.96 * float(np.std(v, ddof=1)) / len(v) ** 0.5
        out.setdefault(name, {})[k] = [round(float(np.mean(v)), 4), round(half, 4), len(v)]

    for name, lives in sorted(cell.items()):
        arm, mates = name.rsplit("_", 1)
        base = cell[f"cap_{mates}"]
        for k in SHOW:
            put(name, k, [q[k] for q in lives.values() if k in q])
            if arm != "cap":
                both = [s for s in lives if s in base and k in lives[s] and k in base[s]]
                put(f"{mates}: {arm}-cap", k, [lives[s][k] - base[s][k] for s in both])
    return out


def used(seed: int, wiring: int) -> list[tuple[int, bool, float, float]]:
    """How often was each entry of a Spark's own cue in on it when it was wrong, and when right?
    One row an entry: seed, does a twin share its place, wrong, right."""
    log: dict[int, tuple[Any, dict[bool, list[np.ndarray]]]] = {}
    lose, gain, learn = proven.Proving.lose, proven.Proving.gain, proven.Proving.learn
    missed = [False]  # a unit that did not fire opens up again: a gain, but no right verdict

    def note(e: Any, right: bool, x: np.ndarray) -> None:
        log.setdefault(id(e), (e, {True: [], False: []}))[1][right].append(x.copy())

    def lost(self: Any, e: Any, x: np.ndarray) -> None:
        note(e, False, x)
        lose(self, e, x)

    def won(self: Any, e: Any, x: np.ndarray) -> None:
        if not missed[0]:
            note(e, True, x)
        gain(self, e, x)

    def learned(self: Any, s: Any) -> None:
        missed[0] = True
        learn(self, s)
        missed[0] = False

    proven.Proving.lose, proven.Proving.gain = lost, won  # type: ignore[method-assign]
    proven.Proving.learn = learned  # type: ignore[method-assign]
    try:
        r = exp11.job((seed, "cap", wiring, "often"))
    finally:
        proven.Proving.lose, proven.Proving.gain = lose, gain  # type: ignore[method-assign]
        proven.Proving.learn = learn  # type: ignore[method-assign]
    cues, rows = [set(c) for c in r["cues"]], []
    for e, x in log.values():
        if min(len(x[False]), len(x[True])) < 10:
            continue
        own = set(e.source[~e.side].tolist())
        whose = max(range(len(cues)), key=lambda i: len(own & cues[i]))
        wrong, right = np.mean(x[False], 0), np.mean(x[True], 0)
        for i in np.flatnonzero(~e.side):
            shared = any(int(e.source[i]) in c for j, c in enumerate(cues) if j != whose)
            rows.append((seed, shared, float(wrong[i]), float(right[i])))
    return rows


def totals(rows: list[dict[str, Any]], every: list[Any]) -> dict[str, Any]:
    out = summed(rows)
    for name, want in (("shared", True), ("alone", False)):
        v = np.array([x[2:] for x in every if x[1] is want])
        wrong, right = (round(float(x), 4) for x in v.mean(0))
        out[f"used_{name}"] = {"wrong": wrong, "right": right, "entries": len(v)}
    return out


def configured(todo: list[tuple[Any, ...]], looked: list[int]) -> dict[str, Any]:
    c = exp11.configured("all", todo)
    c["cells"] = [[m, x] for m, arms in CELLS.items() for x in arms]
    for name, blame in BLAMES.items():
        c["arms"][name] = {**c["arms"]["cap"], "blame": vars(blame)}
    same = {"birth": ALIKE[0], "fan": ALIKE[1], "gather": Gather(), "second": Second()}
    c["every_arm"] = {k: vars(v) for k, v in same.items()} | {
        "rule": {k: "never" if v == float("inf") else v for k, v in vars(RULE).items()}
    }
    return {**c, "used_seeds": looked}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[498, 514], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=900, help="the first of the eight")
    p.add_argument("--part", choices=("all",), default="all")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    if a.check:
        every = json.loads((a.out / "used.json").read_text())
        if totals(load(a.out), every) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    seeds = list(range(*a.seeds))
    looked = seeds[:8]
    todo = [(s, x, a.wirings + s % 8, m) for s in seeds for m, arms in CELLS.items() for x in arms]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:
        rows = pool.map(exp11.job, todo, chunksize=11)
        every = [
            x
            for y in pool.starmap(used, [(s, a.wirings + s % 8) for s in looked], chunksize=1)
            for x in y
        ]
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    (a.out / "used.json").write_text(json.dumps(every) + "\n")
    summary = totals(rows, every)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    write_result("try12.py", a, seeds, configured(todo, looked), summary)


if __name__ == "__main__":
    main()
