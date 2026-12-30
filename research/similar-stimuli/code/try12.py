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
from exp1 import RULE
from exp3 import ALIKE
from gather import Gather
from second import Second

BLAMES = {"blame": Blame(), "blame2": Blame(keep=0.95, half=0.25)}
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


def used(seed: int) -> list[tuple[bool, float, float]]:
    """How often was each entry of a Spark's own cue in on it when it was wrong, and when right?
    One row an entry: does a twin share its place, wrong, right."""
    log: dict[int, tuple[Any, dict[bool, list[np.ndarray]]]] = {}
    lose, gain = proven.Proving.lose, proven.Proving.gain

    def note(e: Any, right: bool, x: np.ndarray) -> None:
        log.setdefault(id(e), (e, {True: [], False: []}))[1][right].append(x.copy())

    def lost(self: Any, e: Any, x: np.ndarray) -> None:
        note(e, False, x)
        lose(self, e, x)

    def won(self: Any, e: Any, x: np.ndarray) -> None:
        note(e, True, x)
        gain(self, e, x)

    proven.Proving.lose, proven.Proving.gain = lost, won  # type: ignore[method-assign]
    try:
        r = exp11.job((seed, "cap", 900 + seed % 8, "often"))
    finally:
        proven.Proving.lose, proven.Proving.gain = lose, gain  # type: ignore[method-assign]
    cues, rows = [set(c) for c in r["cues"]], []
    for e, x in log.values():
        if min(len(x[False]), len(x[True])) < 10:
            continue
        own = set(e.source[~e.side].tolist())
        whose = max(range(len(cues)), key=lambda i: len(own & cues[i]))
        wrong, right = np.mean(x[False], 0), np.mean(x[True], 0)
        for i in np.flatnonzero(~e.side):
            shared = any(int(e.source[i]) in c for j, c in enumerate(cues) if j != whose)
            rows.append((shared, float(wrong[i]), float(right[i])))
    return rows


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--jobs", type=int, default=4)
    a.add_argument("--check", action="store_true", help="only sum the raw rows up again")
    o = a.parse_args()
    raw = o.out / "raw.jsonl.gz"
    if not o.check:
        o.out.mkdir(parents=True, exist_ok=True)
        todo = [(s, arm, 900 + s % 8, m) for s in range(498, 514) for m, arms in (
            ("often", ("cap", "shift", "blame", "blame2", "open")),
            ("rare", ("cap", "blame", "blame2")), ("none", ("cap", "blame", "blame2")),
        ) for arm in arms]  # fmt: skip
        with Pool(o.jobs) as p, gzip.open(raw, "wt") as f:
            for r in p.imap(exp11.job, todo):
                f.write(json.dumps(r) + "\n")
        with Pool(o.jobs) as p:
            every = [x for rows in p.map(used, range(498, 506)) for x in rows]
        (o.out / "used.json").write_text(json.dumps(every) + "\n")
    with gzip.open(raw, "rt") as f:
        s = summed([json.loads(x) for x in f])
    every = json.loads((o.out / "used.json").read_text())
    for name, want in (("shared", True), ("alone", False)):
        v = np.array([x[1:] for x in every if x[0] is want])
        wrong, right = (round(float(x), 4) for x in v.mean(0))
        s[f"used_{name}"] = {"wrong": wrong, "right": right, "entries": len(v)}
    (o.out / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
