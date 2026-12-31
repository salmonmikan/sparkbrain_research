"""Counted after the run of experiment 3, for the note only: no pass line uses it.

python research/scene-or-rule/code/look3.py [--results DIR] [--out OUT]

why       ``after_first`` apart for the scene that was away and the others, [share, reads]
row_full  how many Sparks lost their protection, and how many of those were not given up by a seat
grew      the growth in every life, sorted
missing   lives of ``shed`` in which a Spark of the scene away was gone when it came back, with
          how long before the return its rule had last changed (visits; -1: never)
old_left  share of the Sparks of rules given up still alive so many minutes later, a and b:
          [minutes, share, Sparks]; back: how many of those alive after ten are of a rule that the
          same seat had taken up again by then; right: how often the Sparks were right again after
          they were given up, those gone within ten minutes and the others; shared, alone: [share
          alive after ten, right how often since, Sparks] where another scene had this very pair at
          that time or none had (the stretch is told from the share of the life gone by)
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


def after(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    got: dict[str, list[float]] = {"away": [], "stay": []}
    for r in rows:
        plan = PLANS[r["part"]]
        start = plan.first + plan.times * plan.then + plan.away + 4
        for x in r["reads"]:
            if x["v"] >= start and "third" not in x:
                s = r["where"][x["v"]]
                got["away" if s == r["gone_scene"] else "stay"] += won(r, x["hits"], s, plan.times)
    return {k: [float(np.mean(x)), len(x)] for k, x in got.items()}


def missing(rows: list[dict[str, Any]]) -> list[list[Any]]:
    out = []
    for r in rows:
        plan, s = PLANS[r["part"]], r["gone_scene"]
        for i, x in enumerate(r["held"][s]):
            if x == 0:
                last = [k for k, c in enumerate(r["changes"]) if c == [s, i]]
                ago = (plan.times - last[-1]) * plan.then + plan.away if last else -1
                out.append([r["seed"], s, i, ago])
    return out


def old_left(rows: list[dict[str, Any]]) -> dict[str, Any]:
    got, minute, ten = {}, 60_000, 600_000
    out: dict[str, Any] = {"back": 0, "right": [[], []], "shared": [], "alone": []}
    for m in (5, 10, 20, 30, 45):
        x = [d is None or d >= t + m * minute for r in rows for t, _, d, _ in r["old"]
             if t + m * minute < r["end"]]  # fmt: skip
        got[str(m)] = [float(np.mean(x)), len(x)]
    for r in rows:
        plan = PLANS[r["part"]]
        for t, _, d, n in r["old"]:
            if t + ten >= r["end"]:
                continue
            left = d is None or d >= t + ten
            out["right"][left].append(n)
            ear, pair = next((e, a) for u, e, a, _ in r["bent"] if 0 <= t - u < 5000)
            part = int((t / r["end"] * len(r["where"]) - plan.first) // plan.then + 1)
            now = r["lives"][min(plan.times, max(0, part))]
            out["shared" if any(x[pair[0]] == pair[1] for x in now) else "alone"].append((left, n))
            out["back"] += left and any(
                e == ear and b == pair and t < u < t + ten for u, e, _, b in r["bent"])  # fmt: skip
    out["right"] = [float(np.mean(x)) if x else None for x in out["right"]]
    for k in ("shared", "alone"):
        out[k] = [*np.mean(out[k], 0).tolist(), len(out[k])]
    return {"minutes": got, **out}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    rows = []
    for b in ("a", "b"):
        with gzip.open(a.results / f"exp3_{b}" / "raw.jsonl.gz", "rt") as f:
            rows += [{**json.loads(x), "block": b} for x in f]
    got: dict[str, Any] = {}
    for arm in PLANS["away"].arms:
        mine = [r for r in rows if r["arm"] == arm]
        old = [{o[1] for o in r["old"]} for r in mine]
        lost = [[t for _, t in r["lost"]] for r in mine]
        got[arm] = {
            "why": after(mine), "missing": missing(mine),
            "grew": sorted(quantities(r)["grew"] for r in mine),
            "old_left": {b: old_left([r for r in mine if r["block"] == b]) for b in ("a", "b")}
            | {"both": old_left(mine)},
            "row_full": [float(np.mean([len(set(x)) for x in lost])),
                         float(np.mean([len(set(x) - o) for x, o in zip(lost, old, strict=True)]))],
        }  # fmt: skip
    text = json.dumps(got, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
