"""Experiment 11: does the number of Sparks stop growing when the regulars keep being replaced?

    python research/surprise-birth/code/exp11.py --out OUT --seeds 5600 5624
    python research/surprise-birth/code/exp11.py --out OUT --check     # recompute from raw

The life of experiment 10 (``through``) with both rules, the three regulars replaced every
``turn`` minutes. A Spark hit n times lives about 46 s x (1 + n), so a set that came for
``turn`` minutes is kept for about nine times as long as it came, whatever ``turn`` is: about
nine sets of three are then alive at once, and the number stops growing.

alive    living Sparks: the mean over the last half hour
settles  that over the mean of the half hour before it: 1 if the number has settled
before   Sparks of former regulars alive at the end
stayed   for each former set, by how long ago it stopped coming: the share of its Sparks alive
told     for each former set: told apart at the end (0.5 = not remembered)
within   told, mean over the sets that stopped 10 to 35 minutes ago
beyond   told, mean over the sets that stopped 60 minutes ago or more
fades    within - beyond, life by life
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from exp3 import TRIES
from exp7 import metrics
from exp8 import MUCH
from exp9 import START
from exp10 import MINUTES, RULES10, through
from life import recall, told_apart
from long import EPOCH_MS, SHARE_NEW
from run import ROOT, boot, seconds

ROWS = ("both_5", "today_5")
WITHIN, BEYOND = (10, 35), 60  # minutes since a set stopped coming


def lived(args: tuple[int, str, int, int]) -> dict[str, Any]:
    seed, name, topology, minutes = args
    rule, turn = name.split("_")
    life, sets, new = through(seed, RULES10[rule], int(turn), topology, minutes)
    groups = [*sets, new[-3:]]
    asked = [p for g in groups for p in g]
    hits = recall(life.g, [p[0] for p in asked], TRIES, seed + 10**6)
    told = [
        round(told_apart(hits, asked, (3 * k, 3 * k + 1, 3 * k + 2)), 4) for k in range(len(groups))
    ]
    return {
        "seed": seed, "rule": rule, "turn": int(turn), "minutes": minutes,
        "told": told[:-1][::-1],  # the regulars of now first
        "last": told[-1],
        "alive": np.array(life.alive[3:]).reshape(minutes, 60).mean(1).round(3).tolist(),
        "births": [[s.t, s.label, s.died] for s in life.sparks],
        "max_hz": max(seconds(life.rate)),
    }  # fmt: skip


def since(minutes: int, turn: int, n: int) -> np.ndarray:
    """Minutes since each of the n sets stopped, the set of now first (it may be cut short)."""
    return np.array([0, *(minutes - turn * (n - k) for k in range(1, n))])


def stayed(row: dict[str, Any]) -> list[float]:
    """Share of the three stimuli of each set that still have a Spark, the set of now first."""
    n = len(row["told"])
    have = {label for _, label, died in row["births"] if died is None}
    return [sum(f"set{k}_{i}" in have for i in range(3)) / 3 for k in reversed(range(n))]


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    names = list(dict.fromkeys(f"{r['rule']}_{r['turn']}" for r in rows))
    each: dict[str, dict[str, np.ndarray]] = {}
    out: dict[str, Any] = {"max_hz": {}, "way": {}, "told": {}, "stayed": {}}
    for name in names:
        of = [r for r in rows if f"{r['rule']}_{r['turn']}" == name]
        of.sort(key=lambda r: r["seed"])
        turn = of[0]["turn"]
        alive = np.array([r["alive"] for r in of], float)
        told, kept = (np.array([f(r) for r in of], float) for f in (lambda r: r["told"], stayed))
        ago = since(of[0]["minutes"], turn, told.shape[1])
        before = [
            sum(d is None and x.startswith("set") and not x.startswith(f"set{len(r['told']) - 1}_")
                for _, x, d in r["births"]) for r in of
        ]  # fmt: skip
        put = {
            "alive": alive[:, -30:].mean(1),
            "settles": alive[:, -30:].mean(1) / alive[:, -60:-30].mean(1),
            "before": np.array(before, float),
            "now": told[:, 0],
            "last": np.array([r["last"] for r in of], float),
            "within": told[:, (ago >= WITHIN[0]) & (ago <= WITHIN[1])].mean(1),
        }
        if (ago >= BEYOND).any():
            put["beyond"] = told[:, ago >= BEYOND].mean(1)
            put["fades"] = put["within"] - put["beyond"]
        for k, x in put.items():
            each.setdefault(k, {})[name] = x
        out["way"][name] = alive.reshape(len(of), -1, 5).mean((0, 2)).round(2).tolist()
        out["told"][name] = told.mean(0).round(3).tolist()
        out["stayed"][name] = kept.mean(0).round(3).tolist()
        out["max_hz"][name] = max(r["max_hz"] for r in of)
    for k, x in each.items():
        out[k] = {n: boot(v) for n, v in x.items()}
        for turn in {n.split("_")[1] for n in x}:
            if f"both_{turn}" in x and f"today_{turn}" in x:
                out[k][f"both-today_{turn}"] = boot(x[f"both_{turn}"] - x[f"today_{turn}"])
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5600, 5624], help="first, last + 1")
    p.add_argument("--rows", nargs="+", default=list(ROWS), help="rule_minutes")
    p.add_argument("--minutes", type=int, default=MINUTES)
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            again = count([json.loads(x) for x in f])
        if json.loads(json.dumps(again)) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for r in pool.imap(lived, [(x, n, a.topology, a.minutes) for x in seeds for n in a.rows]):
            rows.append(r)
            print(r["seed"], r["rule"], r["turn"], r["alive"][-1], r["told"], flush=True)
    with gzip.open(raw_file, "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(count(json.loads(json.dumps(rows)))))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "surprise-birth",
        "agent": "claude-duet",
        "command": f"python research/surprise-birth/code/exp11.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} --minutes {a.minutes} "
        f"--rows {' '.join(a.rows)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "rows": a.rows, "much": MUCH, "start": START, "rule": "slow", "arm": "reuse",
            "topology": a.topology, "minutes": a.minutes, "tries": TRIES,
            "epoch_ms": EPOCH_MS, "share_new": SHARE_NEW, "within": WITHIN, "beyond": BEYOND,
        },
        "metrics": metrics({k: v for k, v in summary.items() if k not in ("told", "stayed")}),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
