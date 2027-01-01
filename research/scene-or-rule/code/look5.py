"""Counted after the result of experiment 5 was seen, from the raw rows alone: no pass lines.

python research/scene-or-rule/code/look5.py [--results DIR] [--out OUT]

seat: end of stretches 5 to 8, share of the four scenes with a seat that has exactly its rules.
right_when_known, right_when_not: the rest of now comes most, in the late visits in which the
      scene was known and in the others
after: the scene that changed is known at its 1st, 2nd ... 8th visit after the change
bends: how often a seat took another pair, per life: to the rule that the scene has now, away
      from a rule it still has, neither. (A seat has the scene with which it shares most before.)
away: the seat of the scene that then goes away for 14 minutes: right before it goes; of those,
      lost by the time it comes back; of the lost, those that had taken another pair meanwhile
seats: how many seats there are at the end of stretch 8, and how many of them are no scene's
better: in how many wirings the scene is known more often with ``clear`` than with ``shed``
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from outgrow import PLANS, quantities, won

HERE = Path(__file__).resolve().parents[1]


def begins(row: dict[str, Any], n: int) -> np.ndarray:
    """When each visit began, from the last touches of the births: the rows keep no times, so the
    waits are drawn again as in ``live``."""
    from scene import GAP, TAP
    from seats import NEAR

    plan = PLANS[row["part"]]
    rng = np.random.default_rng([row["seed"], 214])
    rng.integers(0, 4, n)
    rng.integers(4)
    rng.integers(0, 3, plan.away)
    for _ in range(2 * n):
        rng.permutation(3)
    wait = rng.integers(900, 1500, (n, 7))
    each = 3 * TAP + wait.sum(1) + 6 * (NEAR + GAP + 2)
    t = 3000 + np.concatenate([[0], np.cumsum(each)])
    return 3000 + (t - 3000) * (row["end"] - 3000) / (t[-1] - 3000)


def bends(row: dict[str, Any]) -> list[int]:
    plan, got = PLANS[row["part"]], [0, 0, 0]
    at = begins(row, len(row["where"]))
    seats: dict[int, dict[int, int]] = {}
    events = [(t, 0, e, dict(on)) for t, e, on in row["taken"]]
    events += [(t, 1, e, tuple(new)) for t, e, _, new in row["bent"]]
    events += [(t, 2, e, None) for t, e in row["gone"]]
    for t, kind, e, what in sorted(events, key=lambda x: x[:3]):
        if kind == 0:
            seats[e] = dict(what)
        elif kind == 2:
            seats.pop(e, None)
        elif e in seats:
            v = int(np.searchsorted(at, t)) - 1
            part = min(max(0, (v - plan.first) // plan.then + 1), plan.times)
            rules, (i, r), has = row["lives"][part], what, seats[e]
            s = max(range(4), key=lambda s: sum(has.get(j) == x for j, x in enumerate(rules[s])))
            got[0 if rules[s][i] == r else 1 if has.get(i) == rules[s][i] else 2] += 1
            has[i] = r
    return got


def away(row: dict[str, Any]) -> tuple[bool, bool, bool]:
    plan = PLANS[row["part"]]
    turn = plan.first + plan.times * plan.then
    at, scene = begins(row, len(row["where"])), row["gone_scene"]
    rule = [list(p) for p in enumerate(row["lives"][-1][scene])]
    had = [e for e, on in row["seats"][plan.times] if on == rule]
    kept = any(on == rule for _, on in row["seats"][plan.times + 1])
    bent = any(e in had and at[turn] < t < at[turn + plan.away] for t, e, *_ in row["bent"])
    return bool(had), kept, bent


def look(rows: list[dict[str, Any]]) -> dict[str, Any]:
    seat, right, wrong, after, moved = [], [], [], [[] for _ in range(8)], []
    left, many, none = [away(r) for r in rows], [], []
    for row in rows:
        plan = PLANS[row["part"]]
        ends = [plan.first + k * plan.then for k in range(plan.times + 1)]
        for k in range(plan.times // 2 + 1, plan.times + 1):
            has = [[tuple(p) for p in on] for _, on in row["seats"][k]]
            seat += [sorted(enumerate(x)) in has for x in row["lives"][k]]
        rules = [[list(p) for p in enumerate(x)] for x in row["lives"][plan.times]]
        many.append(len(row["seats"][plan.times]))
        none.append(sum(on not in rules for _, on in row["seats"][plan.times]))
        for k in range(1, plan.times + 1):
            here = [v for v in range(ends[k - 1], ends[k])
                    if row["where"][v] == row["changes"][k - 1][0]]  # fmt: skip
            for j, v in enumerate(here[:8]):
                after[j].append(row["knew"][v])
        for r in row["reads"]:
            part = (r["v"] - plan.first) // plan.then + 1
            if r["late"] and "third" not in r and plan.times // 2 < part <= plan.times:
                x = float(np.mean(won(row, r["hits"], row["where"][r["v"]], part)))
                (right if row["knew"][r["v"]] else wrong).append(x)
        moved.append(bends(row))
    some = {"seat": seat, "right_when_known": right, "right_when_not": wrong}
    return {k: round(float(np.mean(x)), 3) for k, x in some.items()} | {
        "known": round(len(right) / (len(right) + len(wrong)), 3),
        "after": [round(float(np.mean(x)), 3) for x in after],
        "seats": [round(float(np.mean(many)), 2), round(float(np.mean(none)), 2)],
        "away": [
            sum(h for h, _, _ in left),
            sum(h and not k for h, k, _ in left),
            sum(h and b and not k for h, k, b in left),
        ],
        "bends": np.mean(moved, 0).round(2).tolist(),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    out: dict[str, Any] = {}
    for name, blocks in (("tenth", "ab"), ("none", ["none"]), ("fifth", ["fifth"])):
        rows = []
        for b in blocks:
            with gzip.open(a.results / f"exp5_{b}" / "raw.jsonl.gz", "rt") as f:
                rows += [json.loads(x) for x in f]
        by = {(r["seed"], r["arm"]): quantities(r)["knows"] for r in rows}
        seeds = sorted({s for s, _ in by})
        out[name] = {arm: look([r for r in rows if r["arm"] == arm]) for arm in ("shed", "clear")}
        out[name]["better"] = [sum(by[s, "clear"] > by[s, "shed"] for s in seeds), len(seeds)]
    text = json.dumps(out, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
