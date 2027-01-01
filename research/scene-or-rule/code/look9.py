"""Counted after the run of experiment 9, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look9.py [--results DIR] [--out OUT]

For each condition, visit by visit of the scene that was away (its first, second, ... after the
return), over the wirings in which it came so often:
known: how often it is known at the last touch; first: how often the rest of now comes most
silent: share of the cues after which none of the cue's three rests came in half of the tries
And, over the first five visits:
live, dead: how often the rest of now comes most, by whether its Spark was alive right before the
      return (the scene's own three rules); n_live, n_dead: how many cues that is
shared, alone: the same by whether another scene has the same rule now
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from outgrow import PLANS, TRIES, won

HERE = Path(__file__).resolve().parents[1]
CASES = ("short", "long", "unmet")
EARLY = 5


def look(rows: list[dict[str, Any]]) -> dict[str, Any]:
    visit: dict[str, list[list[float]]] = {"known": [], "first": [], "silent": []}
    split: dict[str, list[float]] = {"live": [], "dead": [], "shared": [], "alone": []}
    for row in rows:
        plan, s = PLANS[row["part"]], row["gone_scene"]
        start = plan.first + plan.times * plan.then + plan.away
        hits = {r["v"]: r["hits"] for r in row["reads"] if "third" not in r}
        mine = [v for v in range(start, start + plan.back) if row["where"][v] == s and v in hits]
        now = row["lives"][-1]
        for n, v in enumerate(mine):
            w = won(row, hits[v], s, plan.times)
            came = np.array(hits[v], float)[:, :, 0] / TRIES
            most = [max(came[i, list(x)].mean() for x in row["rests"][i]) for i in range(3)]
            for k, x in (("known", row["knew"][v]), ("first", np.mean(w)),
                         ("silent", np.mean(np.array(most) < 0.5))):  # fmt: skip
                while len(visit[k]) <= n:
                    visit[k].append([])
                visit[k][n].append(float(x))
            if n < EARLY:
                for i in range(3):
                    split["live" if row["held"][s][i] > 0 else "dead"].append(w[i])
                    both = any(now[x][i] == now[s][i] for x in range(4) if x != s)
                    split["shared" if both else "alone"].append(w[i])
    out: dict[str, Any] = {k: [round(float(np.mean(x)), 3) for x in y if len(x) == len(rows)]
                           for k, y in visit.items()}  # fmt: skip
    for k, x in split.items():
        out |= {k: float(np.mean(x)) if x else None, f"n_{k}": len(x)}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    got = {}
    for c in CASES:
        with gzip.open(a.results / f"exp9_{c}" / "raw.jsonl.gz", "rt") as f:
            got[c] = look([json.loads(x) for x in f])
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
