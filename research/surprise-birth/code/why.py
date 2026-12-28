"""Looked at after the 30-minute run failed its line: are the old pairs' units gone, or are
they there and no longer say which cue came?

    python research/surprise-birth/code/why.py --out OUT
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from life import recall
from long import through
from run import ARMS, ROOT, RULE

LAST = 50  # touches


def look(args: tuple[int, str]) -> dict[str, Any]:
    seed, arm = args
    life, old, new = through(seed, ARMS[arm], RULE)
    hits = recall(life.g, [p[0] for p in old], 12, seed + 10**6)
    came = np.array([[hits[i, list(p[1])].mean() for p in old] for i in range(3)])
    seen = [sum(e["label"] == f"old{i}" for e in life.touches) for i in range(3)]
    late = [[e["surprise"] for e in life.touches if e["label"] == f"old{i}"] for i in range(3)]
    mine = [[s for s in life.at.values() if s.label == f"old{i}"] for i in range(3)]
    return {
        "seed": seed,
        "arm": arm,
        "own": float(np.diag(came).mean()),  # spikes per place after its own cue
        "other": float((came.sum() - np.trace(came)) / 6),  # after another old pair's cue
        "alive": [len(x) for x in mine],
        "fires_per_coming": [len(s.fired) / n for x, n in zip(mine, seen, strict=True) for s in x],
        "late_surprise": [float(np.mean(x[-LAST:])) for x in late],
        "new_alive": sum(s.label.startswith("new") for s in life.at.values()),
        "new_alive_unseen_5min": sum(
            s.label.startswith("new") and int(s.label[3:]) < len(new) - 10 for s in life.at.values()
        ),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[1000, 1012])
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    seeds = list(range(*a.seeds))
    with Pool(a.jobs) as pool:
        rows = pool.map(look, [(s, arm) for s in seeds for arm in ("surprise", "never")], 1)
    mine = [r for r in rows if r["arm"] == "surprise"]
    metrics = {f"{k}__{arm}": float(np.mean([r[k] for r in rows if r["arm"] == arm]))
               for arm in ("surprise", "never") for k in ("own", "other")}  # fmt: skip
    metrics |= {
        "old_with_unit": float(np.mean([n > 0 for r in mine for n in r["alive"]])),
        "fires_per_coming": float(np.mean([x for r in mine for x in r["fires_per_coming"]])),
        "late_surprise": float(np.mean([r["late_surprise"] for r in mine])),
        "new_alive": float(np.mean([r["new_alive"] for r in mine])),
        "new_alive_unseen_5min": float(np.mean([r["new_alive_unseen_5min"] for r in mine])),
    }
    a.out.mkdir(parents=True, exist_ok=True)
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    (a.out / "rows.json").write_text(json.dumps(rows, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "surprise-birth",
        "agent": "claude-duet",
        "command": f"python research/surprise-birth/code/why.py --out {where}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"minutes": 30, "topology": 41, "rule": "slow"},
        "metrics": metrics,
        "raw": [f"{where}/rows.json"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
