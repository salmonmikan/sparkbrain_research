"""Counted after the result of experiment 6 was seen, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look6.py [--results DIR] [--out OUT]

For each form, over the 32 wirings with exceptions:
lives: in how many each scene had a seat with exactly its rules at the end of stretch 8
late: of the 256 changes, how many scenes still had no such seat at the end of their stretch
two_near: of those, how many had two seats or more that were one pair short of the scene's rules
one_near: the same with exactly one such seat
went, lost: how often a scene had a seat when it went away; of those, gone when it came back
known_late, known_other: share of the late visits in which the scene is known, in the stretches
      after such a change and in the others
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from outgrow import PLANS

HERE = Path(__file__).resolve().parents[1]


def look(rows: list[dict[str, Any]]) -> dict[str, float]:
    got = dict.fromkeys(("lives", "late", "two_near", "one_near", "went", "lost"), 0.0)
    known: dict[str, list[float]] = {"known_late": [], "known_other": []}
    for row in rows:
        plan = PLANS[row["part"]]
        sets = [[{(i, r) for i, r in enumerate(x)} for x in y] for y in row["lives"]]
        at = [[{tuple(p) for p in on} for _, on in x] for x in row["seats"]]
        got["lives"] += all(x in at[plan.times] for x in sets[-1])
        for k, (s, _) in enumerate(row["changes"], 1):
            late = sets[k][s] not in at[k]
            end = plan.first + k * plan.then
            visits = row["knew"][end - plan.last : end]
            known["known_late" if late else "known_other"].append(float(np.mean(visits)))
            if late:
                near = sum(len(on & sets[k][s]) == 2 for on in at[k])
                got["late"] += 1
                got["two_near"] += near >= 2
                got["one_near"] += near == 1
        for k, s in enumerate(row["gone_scenes"]):
            had, has = (sets[-1][s] in at[plan.times + 2 * k + x] for x in (0, 1))
            got["went"] += had
            got["lost"] += had and not has
    return got | {k: float(np.mean(x)) for k, x in known.items()}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp6_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [json.loads(x) for x in f]
    text = json.dumps({arm: look([r for r in rows if r["arm"] == arm])
                       for arm in ("clear", "spare")}, indent=1)  # fmt: skip
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
