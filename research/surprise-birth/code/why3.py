"""Looked at after experiment 3: why are the old pairs told apart less often with ``reuse``?

    python research/surprise-birth/code/why3.py --out OUT --seeds 3000 3012

At the end of an hour of ``pairs``, every old pair's cue is given to frozen copies. How often
does its own Spark fire, how often another old pair's, and how many of the cue's three places
are enough for a Spark?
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
from exp3 import ARMS, TRIES
from life import CURRENT, recall, told_apart
from long import through
from reuse import Reuse, Reusing
from run import ROOT, RULES


def look(args: tuple[int, str, int]) -> dict[str, Any]:
    seed, name, minutes = args
    birth, reuse = ARMS[name]

    def make(seed: int, birth: Any, *rest: Any, reuse: Reuse = reuse) -> Reusing:
        return Reusing(seed, birth, reuse, *rest)

    life, old, new = through(seed, birth, RULES["slow"], 41, minutes, make)
    asked = old + new[-3:]
    hits = recall(life.g, [p[0] for p in asked], TRIES, seed + 10**6)
    came = np.array([[hits[i, list(p[1])].mean() for p in old] for i in range(3)])
    mine = [[s for s in life.at.values() if s.label == f"old{i}"] for i in range(3)]
    fires = np.zeros((3, 3))  # cue, whose Spark
    for k in range(TRIES):
        noise = int(np.random.SeedSequence([seed, 7, k]).generate_state(1)[0])
        for i in range(3):
            twin = life.g.frozen(noise, 240)
            twin.run(200)
            twin.inject([(0, r, CURRENT) for r in old[i][0]])
            _, u, _ = twin.run(18)
            fires[i] += [any((u == s.unit).any() for s in mine[j]) for j in range(3)]
    fires /= TRIES
    s = life.g.state()
    enough = []
    for unit in life.at:
        w = np.sort(s["w"][s["dst"] == unit])[::-1]
        enough.append(int(np.searchsorted(np.cumsum(w), birth.threshold * 1.05) + 1))
    share = [len(set(old[i][0]) & set(old[j][0])) for i in range(3) for j in range(3) if i != j]
    other = [fires[i, j] for i in range(3) for j in range(3) if i != j]
    return {
        "seed": seed, "arm": name, "old": told_apart(hits, asked, (0, 1, 2)),
        "after_own": float(np.diag(came).mean()),  # spikes per place that follows
        "after_other": float((came.sum() - np.trace(came)) / 6),
        "fires_own": float(np.diag(fires).mean()), "fires_other": float(np.mean(other)),
        "others": other, "share": share, "enough": enough,
        "listens": [int((s["dst"] == u).sum()) for u in life.at],
        "lag": [[float(x.delay[0]) for x in m] for m in mine],
    }  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[3000, 3012])
    p.add_argument("--arms", nargs="+", default=["reuse", "own"])
    p.add_argument("--minutes", type=int, default=60)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    seeds = list(range(*a.seeds))
    with Pool(a.jobs) as pool:
        rows = pool.map(look, [(s, arm, a.minutes) for s in seeds for arm in a.arms], 1)
    metrics: dict[str, float] = {}
    for arm in a.arms:
        its = [r for r in rows if r["arm"] == arm]
        for k in ("old", "after_own", "after_other", "fires_own", "fires_other"):
            metrics[f"{k}__{arm}"] = float(np.mean([r[k] for r in its]))
        for n in (0, 1, 2):  # another cue that shares this many places
            got = [x for r in its for x, m in zip(r["others"], r["share"], strict=True) if m == n]
            metrics[f"fires_other_sharing{n}__{arm}"] = float(np.mean(got)) if got else -1.0
        two = [x <= 2 for r in its for x in r["enough"]]
        metrics[f"two_are_enough__{arm}"] = float(np.mean(two))
    a.out.mkdir(parents=True, exist_ok=True)
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    (a.out / "rows.json").write_text(json.dumps(rows) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "surprise-birth",
        "agent": "claude-duet",
        "command": f"python research/surprise-birth/code/why3.py --out {where}"
        f" --seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(a.arms)} --minutes {a.minutes}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {"minutes": a.minutes, "topology": 41, "rule": "slow"},
        "metrics": metrics,
        "raw": [f"{where}/rows.json"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
