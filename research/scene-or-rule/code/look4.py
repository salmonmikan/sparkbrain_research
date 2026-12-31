"""Counted after the run of experiment 4, for the note only: no pass line uses it.

python research/scene-or-rule/code/look4.py [--results DIR] [--out OUT]

For the visits read at the end of stretches 5 to 8 (as ``stands`` and ``first``), every arm:
by_odd   how many of the first five cues of the visit were followed by a rest out of rule (0, 1,
         2 or more): [share standing in a seat of this scene, right rest most, visits]
last     as above, visits without any, apart by when the last one had come: in the visit before
         (1) or earlier (0)
given    [standing right, right rest most, visits] where a seat of this scene goes, and where not
seat     share of the scenes that have a seat with their three pairs at the end of these stretches
none     share of the visits in which no ring goes at the last touch; other: that of another scene

For the whole life:
lost     how often a life a Spark lost its protection though the rest that had come at its birth
         (the lot counted in) was still the rule of the scene it was born in: [while that scene
         was there, while another was]; dead: the same where it was no longer the rule of any
held     of the scene that was away, just before it came back: [lives with a seat of its three
         pairs, lives with such a seat and a Spark for each, lives]
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any

import numpy as np
from outgrow import PLANS, won
from scene import TAP

HERE = Path(__file__).resolve().parents[1]


def odd(row: dict[str, Any]) -> np.ndarray:
    """The lot as ``outgrow.live`` drew it (visits x touches)."""
    lot = np.random.default_rng([row["seed"], 215])
    return lot.random((len(row["where"]), 6)) < PLANS[row["part"]].odd


def came(row: dict[str, Any]) -> np.ndarray:
    """The rest that followed each cue (visits x touches), out of rule or not."""
    n, plan = len(row["where"]), PLANS[row["part"]]
    lot = np.random.default_rng([row["seed"], 215])
    lot.random((n, 6))
    shift = np.where(odd(row), lot.integers(1, 3, (n, 6)), 0)
    rule = [[rules(row, plan, v)[s][i] for cycle in row["order"][v] for i in cycle]
            for v, s in enumerate(row["where"])]  # fmt: skip
    return (np.array(rule) + shift) % 3


def rules(row: dict[str, Any], plan: Any, v: int) -> list[list[int]]:
    return row["lives"][min(max(0, (v - plan.first) // plan.then + 1), plan.times)]


def times(row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """When each visit began, and when each of its rests came (ms): the waits as
    ``outgrow.live`` drew them."""
    plan, n = PLANS[row["part"]], len(row["where"])
    rng = np.random.default_rng([row["seed"], 214])
    rng.integers(0, 4, n), rng.integers(4), rng.integers(0, 3, plan.away)
    for _ in range(2 * n):
        rng.permutation(3)
    wait = rng.integers(900, 1500, (n, 7))
    fixed = (row["end"] - 3000 - wait.sum()) / n
    begun = 3000 + np.concatenate([[0], np.cumsum(wait.sum(1) + fixed)])
    pair = (fixed - 3 * TAP) / 6  # a cue, the gap and its rest
    rest = begun[:-1, None] + 3 * TAP + np.cumsum(wait[:, :6], 1) + pair * np.arange(1, 7)
    return begun, rest


def life(rows: list[dict[str, Any]]) -> dict[str, list[float]]:
    lost, dead, held = np.zeros(2), np.zeros(2), np.zeros(3, int)
    for row in rows:
        plan, (begun, at), went = PLANS[row["part"]], times(row), came(row)
        born = {x[0]: x[1] for x in row["births"]}

        for t, b in row["lost"]:
            if ":" in born[b]:
                continue
            s, i = int(born[b][0]), int(born[b][1])
            v, w = (int(np.searchsorted(begun, x)) - 1 for x in (t, b))
            twice = [k for k, x in enumerate(x for y in row["order"][w] for x in y) if x == i]
            k = min(twice, key=lambda k: abs(at[w, k] - b))
            rest, now = int(went[w, k]), rules(row, plan, v)
            if now[s][i] == rest:
                lost[int(row["where"][v] != s)] += 1
            elif all(x[i] != rest for x in now):
                dead[int(row["where"][v] != s)] += 1
        s = row["gone_scene"]
        want = {(i, r) for i, r in enumerate(row["lives"][-1][s])}
        seat = any({tuple(p) for p in on} == want for _, on in row["seats"][-2])
        held += [seat, seat and min(row["held"][s]) > 0, 1]
    return {"lost": (lost / len(rows)).round(2).tolist(),
            "dead": (dead / len(rows)).round(2).tolist(), "held": held.tolist()}  # fmt: skip


def look(rows: list[dict[str, Any]]) -> dict[str, Any]:
    got: dict[str, list[Any]] = {}
    for row in rows:
        plan, out = PLANS[row["part"]], odd(row)
        ends = [plan.first + k * plan.then for k in range(plan.times + 1)]
        for part in range(plan.times // 2 + 1, plan.times + 1):
            sets = [{(i, r) for i, r in enumerate(x)} for x in row["lives"][part]]
            seats = [(e, {tuple(p) for p in on}) for e, on in row["seats"][part]]
            for x in sets:
                got.setdefault("seat", []).append(any(on == x for _, on in seats))
            for r in row["reads"]:
                v = r["v"]
                if not (r["late"] and "third" not in r and ends[part - 1] <= v < ends[part]):
                    continue
                here, ear = row["where"][v], row["stood"][v]
                right = any(e == ear and on == sets[here] for e, on in seats)
                one = (right, float(np.mean(won(row, r["hits"], here, part))))
                n = int(out[v, :5].sum())
                got.setdefault(f"by_odd_{min(n, 2)}", []).append(one)
                if n == 0:
                    got.setdefault(f"last_{int(out[v - 1].any())}", []).append(one)
                got.setdefault(f"given_{int(right)}", []).append(one)
                got.setdefault("none", []).append(ear < 0)
                got.setdefault("other", []).append(ear >= 0 and not right)
    return {k: [round(float(y), 4) for y in np.atleast_1d(np.mean(x, 0))] + [len(x)]
            for k, x in sorted(got.items())} | life(rows)  # fmt: skip


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    out: dict[str, Any] = {}
    for name, blocks in (("tenth", "ab"), ("none", ["none"]), ("fifth", ["fifth"])):
        rows = []
        for b in blocks:
            with gzip.open(a.results / f"exp4_{b}" / "raw.jsonl.gz", "rt") as f:
                rows += [json.loads(x) for x in f]
        for arm in dict.fromkeys(r["arm"] for r in rows):
            out[f"{name}_{arm}"] = look([r for r in rows if r["arm"] == arm])
    text = json.dumps(out, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
