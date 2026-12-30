"""Experiment 10: two hours with something new all the time. Do the two rules of experiments 8
and 9 let the Sparks pile up, and what is still remembered of what stopped coming long ago?

    python research/surprise-birth/code/exp10.py --out OUT --seeds 5300 5324
    python research/surprise-birth/code/exp10.py --out OUT --check     # recompute from raw

Every 0.9 to 1.5 s one stimulus: seven times in ten one of the three regulars, else the
newcomer, which comes for 30 s and never again. Sparks are reused.

worlds
same   the regulars stay the same for the whole two hours (experiment 3's life, longer)
turn   the regulars are replaced by three others every 20 minutes

rules
today  every hit makes a link harder to forget by 1
both   by 1 + 4 times the share it had faded by (experiment 8), and a newborn's links begin
       at 3 (experiment 9)

alive   living Sparks: the mean over each quarter of an hour, and over the last half hour
grows   the last half hour's over that of minutes 30 to 60: 1 if the number has settled
kind    who the Sparks alive at the end were born for: the regulars of now, the regulars of
        before, newcomers
told    each set of regulars told apart at the end (0.5 = not remembered). In ``turn`` the sets
        stopped coming 0, 20, 40, 60, 80 and 100 minutes ago
last    the three newest newcomers told apart at the end
gone    three newcomers that stopped coming 8 to 9.5 minutes before the end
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
from exp3 import ARMS, TRIES
from exp7 import metrics
from exp8 import MUCH
from exp9 import START
from life import FEW, Pair, recall, told_apart
from long import EPOCH_MS, SHARE_NEW
from run import ROOT, RULES, boot, give, seconds
from spaced import Spaced, Stay

RULES10 = {"today": Stay(), "both": Stay(much=MUCH, start=START)}
WORLDS = {"same": 0, "turn": 20}  # minutes until the regulars are replaced
ROWS = tuple(f"{r}_{w}" for w in WORLDS for r in RULES10)
MINUTES = 120
GONE = slice(-20, -17)  # of the newcomers
KINDS = ("now", "before", "newcomer")


def through(
    seed: int, stay: Stay, turn: int = 0, topology: int = 41, minutes: int = MINUTES
) -> tuple[Spaced, list[list[Pair]], list[Pair]]:
    """The life at its end, the sets of regulars and the newcomers, each in order. With ``turn``
    0 the stimuli are those of ``long.through``, one by one."""
    rng = np.random.default_rng([seed, 8])
    halves = rng.permutation(16).reshape(2, 8)

    def pair(rng: np.random.Generator) -> Pair:
        cue, rest = (tuple(sorted(rng.choice(h, FEW, replace=False).tolist())) for h in halves)
        return cue, rest

    epochs = minutes * 60_000 // EPOCH_MS
    sets, new = [[pair(rng) for _ in range(3)]], [pair(rng) for _ in range(epochs)]
    more = np.random.default_rng([seed, 10])
    turns = -(-minutes // turn) if turn else 1  # a last one cut short counts too
    sets += [[pair(more) for _ in range(3)] for _ in range(turns - 1)]
    birth, reuse = ARMS["reuse"]
    life = Spaced(seed, birth, reuse, RULES["slow"], 3000 + epochs * EPOCH_MS, topology, stay)
    life.run(3000)
    for k in range(epochs):
        end = 3000 + (k + 1) * EPOCH_MS
        n = k * EPOCH_MS // (turn * 60_000) if turn else 0
        while life.g.t < end - 1700:
            fresh = rng.random() < SHARE_NEW
            i = int(rng.integers(3))
            give(life, new[k] if fresh else sets[n][i], f"new{k}" if fresh else f"set{n}_{i}")
            life.run(int(rng.integers(900, 1500)))
        life.run(end - life.g.t)
    return life, sets, new


def lived(args: tuple[int, tuple[str, ...], int, int]) -> list[dict[str, Any]]:
    seed, names, topology, minutes = args
    rows = []
    for name in names:
        rule, world = name.split("_")
        life, sets, new = through(seed, RULES10[rule], WORLDS[world], topology, minutes)
        groups = [*sets, new[-3:], new[GONE]]
        asked = [p for g in groups for p in g]
        hits = recall(life.g, [p[0] for p in asked], TRIES, seed + 10**6)
        told = [
            round(told_apart(hits, asked, (3 * k, 3 * k + 1, 3 * k + 2)), 4)
            for k in range(len(groups))
        ]
        rows.append({
            "seed": seed, "rule": rule, "world": world, "minutes": minutes,
            "told": told[:-2][::-1],  # the regulars of now first
            "last": told[-2],
            "gone": told[-1],
            "alive": np.array(life.alive[3:]).reshape(minutes, 60).mean(1).round(3).tolist(),
            "births": [[s.t, s.label, s.died] for s in life.sparks],
            "max_hz": max(seconds(life.rate)),
        })  # fmt: skip
    return rows


def kinds(row: dict[str, Any]) -> list[int]:
    now = f"set{len(row['told']) - 1}_"
    of = [label for _, label, died in row["births"] if died is None]
    n = sum(x.startswith(now) for x in of)
    fresh = sum(x.startswith("new") for x in of)
    return [n, len(of) - n - fresh, fresh]


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    names = list(dict.fromkeys(f"{r['rule']}_{r['world']}" for r in rows))
    each: dict[str, dict[str, np.ndarray]] = {}
    out: dict[str, Any] = {"max_hz": {}, "way": {}}
    for name in names:
        of = [r for r in rows if f"{r['rule']}_{r['world']}" == name]
        of.sort(key=lambda r: r["seed"])
        alive = np.array([r["alive"] for r in of], float)
        third = alive.shape[1] // 4  # half an hour of the two
        put = {
            "alive": alive[:, -third:].mean(1),
            "grows": alive[:, -third:].mean(1) / alive[:, third : 2 * third].mean(1),
            "last": np.array([r["last"] for r in of], float),
            "gone": np.array([r["gone"] for r in of], float),
            "now": np.array([r["told"][0] for r in of], float),
        }
        for k, kind in enumerate(KINDS):
            put[f"sparks_{kind}"] = np.array([kinds(r)[k] for r in of], float)
        told = np.array([r["told"] for r in of], float)
        for k in range(1, told.shape[1]):
            put[f"ago{20 * k}"] = told[:, k]
        if told.shape[1] > 1:
            put["ago"] = told[:, 1:].mean(1)
        for k, x in put.items():
            each.setdefault(k, {})[name] = x
        out["way"][name] = alive.reshape(len(of), -1, 5).mean((0, 2)).round(2).tolist()
        out["max_hz"][name] = max(r["max_hz"] for r in of)
    for k, x in each.items():
        out[k] = {n: boot(v) for n, v in x.items()}
        for w in WORLDS:
            if f"both_{w}" in x and f"today_{w}" in x:
                out[k][f"both-today_{w}"] = boot(x[f"both_{w}"] - x[f"today_{w}"])
                if k == "alive":
                    out[k][f"both/today_{w}"] = boot(x[f"both_{w}"] / x[f"today_{w}"])
        for r in RULES10:
            if f"{r}_turn" in x and f"{r}_same" in x:
                out[k][f"turn-same_{r}"] = boot(x[f"{r}_turn"] - x[f"{r}_same"])
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5300, 5324], help="first, last + 1")
    p.add_argument("--rows", nargs="+", default=list(ROWS), help="rule_world")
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
    jobs = [(x, (n,), a.topology, a.minutes) for x in seeds for n in a.rows]
    with Pool(a.jobs) as pool:
        for got in pool.imap(lived, jobs):
            rows += got
            r = got[0]
            print(r["seed"], r["rule"], r["world"], r["alive"][-1], r["told"], flush=True)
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
        "command": f"python research/surprise-birth/code/exp10.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} --minutes {a.minutes} "
        f"--rows {' '.join(a.rows)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "rows": a.rows, "much": MUCH, "start": START, "rule": "slow", "arm": "reuse",
            "topology": a.topology, "minutes": a.minutes, "worlds": WORLDS, "tries": TRIES,
            "epoch_ms": EPOCH_MS, "share_new": SHARE_NEW,
        },
        "metrics": metrics(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
