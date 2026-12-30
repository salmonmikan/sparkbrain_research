"""Experiment 7: the same number of comings, in a row or with gaps between them. How long is
the stimulus remembered?

    python research/surprise-birth/code/exp7.py --out OUT --seeds 4400 4464
    python research/surprise-birth/code/exp7.py --out OUT --check     # recompute from raw

Three pairs come ten times each while other stimuli keep coming as in experiment 5. Only when
they come differs (``PLANS``, minutes before the last coming):

row     all ten in a row, at the end
short   every half minute, at the end
grow    gaps that grow by half a minute each time: 0.5, 1, 1.5 ... 4.5 (22.5 minutes in all)
even    the same ten over the same 22.5 minutes, one every 2.5
early   all ten in a row, 22.5 minutes before the others' last coming; then never again
once    only the last coming

The clock of a life is laid out beforehand in slots, one stimulus each. The pairs take the
slots they are due in and the other stimuli all the rest, so the last coming, and everything
after it, is at the same millisecond in every plan. Asked as in experiment 5 on frozen copies,
in the pauses between slots: asking changes nothing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import gzip
import json
import subprocess
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import grow
import numpy as np
from exp3 import ARMS, TRIES
from exp5 import EPOCH_MS, LINE, MINUTE, SHARE_NEW, lengths, stimuli
from exp6 import area
from life import recall, told_apart
from reuse import Reusing
from run import ROOT, RULES, boot, give, seconds

# the plans of one seed share their noise, which takes longer to draw than a life to run
grow.kicks = functools.lru_cache(maxsize=2 * 64)(grow.kicks.__wrapped__)

TIMES, SPAN = 10, 22.5
ROW = None  # in a row
PLANS: dict[str, tuple[float, ...] | None] = {
    "row": ROW,
    "short": tuple(0.5 * k for k in range(9, -1, -1)),
    "grow": tuple(SPAN - 0.25 * k * (k + 1) for k in range(TIMES)),
    "even": tuple(2.5 * k for k in range(9, -1, -1)),
    "early": ROW,
    "once": (0.0,),
}
FORMS = ("reuse", "own")
ALL = (0, 1, 2)
ASK = (0, 1, 2, 3, 4, 5, 6, 7, 8)  # minutes after the last coming
HELD = 8.0  # minutes over which ``held`` is the mean of told apart
ON_THE_WAY = tuple(0.25 + 0.5 * k for k in range(45))  # minutes after the first coming
WATCHED = ("grow", "even", "early")  # asked on the way, too
SLOT = 26  # ms a stimulus takes


def layout(
    seed: int, plan: str, after: float | None = None
) -> tuple[np.ndarray, dict[int, int], int]:
    """When each slot starts, which slots the pairs take, and the first slot of the last round.
    Each coming is a round: the three pairs, one after another."""
    after = max(ASK) if after is None else after  # minutes to live on after the last coming
    rng = np.random.default_rng([seed, 20])
    waits = rng.integers(900, 1500, int((SPAN + 2 + after + 1) * MINUTE / 926))
    at = 3000 + np.concatenate([[0], np.cumsum(waits + SLOT)])
    last = int(np.searchsorted(at, 3000 + (SPAN + 2) * MINUTE))
    rounds = [rng.permutation(3).tolist() for _ in range(TIMES)]
    due = PLANS[plan]
    if due is None:
        end = last if plan == "row" else int(np.searchsorted(at, at[last] - SPAN * MINUTE))
        first = [end - 3 * k for k in range(TIMES - 1, -1, -1)]
    else:
        first = [int(np.searchsorted(at, at[last] - round(d * MINUTE))) for d in due]
        rounds = rounds[-len(first) :]
    taken = {i + j: k for i, r in zip(first, rounds, strict=True) for j, k in enumerate(r)}
    assert len(taken) == 3 * len(first) and min(taken) >= 0
    return at, taken, last


def lived(args: tuple[int, tuple[str, ...], tuple[str, ...], int]) -> list[dict[str, Any]]:
    seed, forms, plans, topology = args
    rows = []
    for plan in plans:
        at, taken, last = layout(seed, plan)
        pairs, _, stay, new = stimuli(seed, int(at[-1] / MINUTE) + 1)
        pairs = pairs[:3]
        rng = np.random.default_rng([seed, 21])
        fresh, which = rng.random(len(at)) < SHARE_NEW, rng.integers(3, size=len(at))
        done = int(at[last + 3])  # the last coming is over
        begun = int(at[last] - SPAN * MINUTE)
        asks = [("after", done + int(m * MINUTE)) for m in ASK]
        if plan in WATCHED:
            asks = [("way", begun + int(m * MINUTE)) for m in ON_THE_WAY] + asks
        for form in forms:
            birth, reuse = ARMS[form]
            life = Reusing(seed, birth, reuse, RULES["slow"], int(at[-1]) + 1000, topology)
            life.run(3000)
            row: dict[str, Any] = {"seed": seed, "plan": plan, "arm": form, "way": [], "after": []}
            todo = list(asks)
            for i in range(len(at) - 1):
                assert life.g.t == at[i]
                while todo and todo[0][1] <= at[i]:
                    hits = recall(life.g, [p[0] for p in pairs], TRIES, seed + 10**6)
                    row[todo.pop(0)[0]].append(told_apart(hits, pairs, ALL))
                if not todo:
                    break
                if i in (last, last + 3):
                    row["before" if i == last else "used"] = used(life)
                if i in taken:
                    give(life, pairs[taken[i]], f"p{taken[i]}")
                elif fresh[i]:
                    k = int(at[i]) // EPOCH_MS
                    give(life, new[k], f"new{k}")
                else:
                    give(life, stay[which[i]], f"s{which[i]}")
                life.run(int(at[i + 1]) - life.g.t)
            assert not todo
            row["born"] = [sum(s.label == f"p{k}" for s in life.sparks) for k in ALL]
            row["max_hz"] = max(seconds(life.rate))
            rows.append(row)
    return rows


def used(life: Reusing) -> list[int]:
    """How often the most used living Spark of each pair has been right; -1 = none lives."""
    s = life.g.state()
    out = [-1] * 3
    for unit, spark in life.at.items():
        if spark.label in ("p0", "p1", "p2"):
            k, n = int(spark.label[1]), int(s["use"][s["src"] == unit].max(initial=0))
            out[k] = max(out[k], n)
    return out


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    asked = np.array(ASK, float)
    told: dict[str, np.ndarray] = {}
    way: dict[str, np.ndarray] = {}
    out: dict[str, Any] = {"there": {}, "used": {}, "born": {}, "max_hz": {}}
    forms = list(dict.fromkeys(r["arm"] for r in rows))
    plans = list(dict.fromkeys(r["plan"] for r in rows))
    for f in forms:
        for p in plans:
            of = [r for r in rows if (r["arm"], r["plan"]) == (f, p)]
            of.sort(key=lambda r: r["seed"])
            if not of:
                continue
            name = f"{f}_{p}"
            told[name] = np.array([r["after"] for r in of], float)
            if p in WATCHED:
                way[name] = np.array([r["way"] for r in of], float)
            # share of the pairs with a Spark of their own just before the last coming
            out["there"][name] = float(np.mean([x >= 0 for r in of for x in r["before"]]))
            out["used"][name] = float(np.mean([r["used"] for r in of]))
            out["born"][name] = float(np.mean([r["born"] for r in of]))
            out["max_hz"][name] = max(r["max_hz"] for r in of)
    held = {k: area(x, asked, HELD) for k, x in told.items()}
    cover = {k: x.mean(1) for k, x in way.items()}
    out["held"] = {k: boot(v) for k, v in held.items()}
    out["cover"] = {k: boot(v) for k, v in cover.items()}
    for f in forms:
        for kind, x, base in (("held", held, "row"), ("held", held, "even"), ("held", held, "once"),
                              ("cover", cover, "even"), ("cover", cover, "early")):  # fmt: skip
            for p in plans:
                a, b = f"{f}_{p}", f"{f}_{base}"
                if a in x and b in x and p != base:
                    out[kind][f"{a}-{base}"] = boot(x[a] - x[b])
    for p in plans:
        if {f"{f}_{p}" for f in FORMS} <= set(held):
            out["held"][f"reuse-own_{p}"] = boot(held[f"reuse_{p}"] - held[f"own_{p}"])
    against = [(k, f"{k.split('_')[0]}_row") for k in told if not k.endswith("_row")]
    out["minutes"] = lengths(told, asked, [x for x in against if x[1] in told])
    out["curve"] = {k: [round(float(v), 4) for v in x.mean(0)] for k, x in told.items()}
    out["way"] = {k: [round(float(v), 4) for v in x.mean(0)] for k, x in way.items()}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[4400, 4464], help="first, last + 1")
    p.add_argument("--arms", nargs="+", choices=FORMS, default=["reuse"])
    p.add_argument("--plans", nargs="+", choices=list(PLANS), default=list(PLANS))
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
        work = [(x, tuple(a.arms), tuple(a.plans), a.topology) for x in seeds]
        for got in pool.imap(lived, work):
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
        "command": f"python research/surprise-birth/code/exp7.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} "
        f"--arms {' '.join(a.arms)} --plans {' '.join(a.plans)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": a.arms, "rule": "slow", "topology": a.topology, "line": LINE, "tries": TRIES,
            "times": TIMES, "span": SPAN, "held": HELD, "ask": ASK,
            "plans": {n: PLANS[n] or "in a row" for n in a.plans},
        },
        "metrics": metrics(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


def metrics(s: dict[str, Any]) -> dict[str, float]:
    return {
        f"{kind}__{k}": v[0] if isinstance(v, list) else v
        for kind, x in s.items()
        if kind not in ("curve", "way")
        for k, v in x.items()
    }


if __name__ == "__main__":
    main()
