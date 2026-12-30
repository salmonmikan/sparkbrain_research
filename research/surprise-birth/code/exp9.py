"""Experiment 9: a stimulus that has come only once is forgotten before it comes again two and a
half minutes later, because its Spark has died by then. What if a newborn Spark goes less
easily?

    python research/surprise-birth/code/exp9.py --out OUT --seeds 5000 5064
    python research/surprise-birth/code/exp9.py --out OUT --check     # recompute from raw

Lives, stimuli and plans (row, even, once) are those of experiments 7 and 8, and so is how
they are asked. The rules (``RULES9``, see spaced.py) all have experiment 8's: a hit counts
1 + 4 times the share the link had faded by.

faded    nothing else: experiment 8's rule
start    a newborn's links begin as hard to forget as if it had been right ``START`` times
silent   a Spark goes only when its links have faded to the share ``DIE``: long after it can
         no longer make its places fire, its stimulus still brings it back
slower   the control: the links out of every Spark fade ``SLOWER`` times slower, newborn or not.
         At 4 a newborn lives exactly as long as under ``start`` (4 x 20 s x ln 10)

What it costs is asked as in experiment 8: ``stay``, ``new``, how many Sparks live, how fast the
field fires. ``new`` stimuli come for half a minute and never again, so their Sparks are the ones
a rule like this keeps for nothing.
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
from exp5 import LINE, lengths
from exp6 import area
from exp7 import PLANS, SPAN, metrics
from exp8 import ASK, COST, HELD, MUCH, lived
from run import ROOT, boot
from spaced import Stay

START, DIE, SLOWER = 3.0, 1e-4, 4.0
RULES9 = {
    "faded": Stay(much=MUCH),
    "start": Stay(much=MUCH, start=START),
    "silent": Stay(much=MUCH, die=DIE),
    "slower": Stay(much=MUCH, slower=SLOWER),
}
EACH = ("even", "once")  # the plans every rule lives through; costs are the mean over them
ROWS = (*(f"{r}_{p}" for r in RULES9 for p in EACH), "faded_row", "start_row")


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    asked = np.array(ASK, float)
    names = list(dict.fromkeys(f"{r['rule']}_{r['plan']}" for r in rows))
    rules = list(dict.fromkeys(n.split("_")[0] for n in names))
    told: dict[str, np.ndarray] = {}
    each: dict[str, dict[str, np.ndarray]] = {k: {} for k in ("held", "stay", "new", "alive")}
    out: dict[str, Any] = {"there": {}, "used": {}, "max_hz": {}}
    for name in names:
        of = [r for r in rows if f"{r['rule']}_{r['plan']}" == name]
        of.sort(key=lambda r: r["seed"])
        told[name] = np.array([r["after"] for r in of], float)
        each["held"][name] = area(told[name], asked, HELD)
        for k in ("stay", "new"):
            each[k][name] = np.array([r[k] for r in of], float)
        # the last ten minutes, once a minute
        each["alive"][name] = np.array([np.mean(r["alive"][-10:]) for r in of])
        out["there"][name] = float(np.mean([x >= 0 for r in of for x in r["before"]]))
        out["used"][name] = float(np.mean([r["used"] for r in of]))
        out["max_hz"][name] = max(r["max_hz"] for r in of)
    for k, x in each.items():
        out[k] = {n: boot(v) for n, v in x.items()}
        plans = [p for p in EACH if all(f"{r}_{p}" in x for r in rules)]
        mean = {r: np.mean([x[f"{r}_{p}"] for p in plans], 0) for r in rules}
        for a in rules:
            for b in ("faded", "slower"):
                if a in ("faded", b) or b not in rules:
                    continue
                for p in PLANS:
                    if f"{a}_{p}" in x and f"{b}_{p}" in x:
                        out[k][f"{a}-{b}_{p}"] = boot(x[f"{a}_{p}"] - x[f"{b}_{p}"])
                out[k][f"{a}-{b}"] = boot(mean[a] - mean[b])
                if k == "alive":
                    out[k][f"{a}/{b}"] = boot(mean[a] / mean[b])
    # what nine more comings, two and a half minutes apart, add to the last one
    held = each["held"]
    out["adds"] = {
        r: boot(held[f"{r}_even"] - held[f"{r}_once"])
        for r in rules
        if f"{r}_even" in held and f"{r}_once" in held
    }
    against = [
        (f"{r}_{p}", f"faded_{p}")
        for r in rules
        for p in PLANS
        if r != "faded" and f"{r}_{p}" in told and f"faded_{p}" in told
    ]
    out["minutes"] = lengths(told, asked, against)
    out["curve"] = {k: [round(float(v), 4) for v in x.mean(0)] for k, x in told.items()}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[5000, 5064], help="first, last + 1")
    p.add_argument("--rows", nargs="+", default=list(ROWS), help="rule_plan")
    p.add_argument("--start", type=float, default=START)
    p.add_argument("--die", type=float, default=DIE)
    p.add_argument("--slower", type=float, default=SLOWER)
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
    rules = {
        "faded": Stay(much=MUCH),
        "start": Stay(much=MUCH, start=a.start),
        "silent": Stay(much=MUCH, die=a.die),
        "slower": Stay(much=MUCH, slower=a.slower),
    }
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(lived, [(x, tuple(a.rows), a.topology, rules) for x in seeds]):
            rows += got
            print(f"seed {got[0]['seed']} done", flush=True)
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
        "command": f"python research/surprise-birth/code/exp9.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} --start {a.start} "
        f"--die {a.die} --slower {a.slower} --rows {' '.join(a.rows)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "rows": a.rows, "much": MUCH, "start": a.start, "die": a.die, "slower": a.slower,
            "rule": "slow", "arm": "reuse", "topology": a.topology, "line": LINE, "tries": TRIES,
            "span": SPAN, "held": HELD, "ask": ASK, "cost": COST,
            "plans": {n: PLANS[n] or "in a row" for n in PLANS},
        },
        "metrics": metrics(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
