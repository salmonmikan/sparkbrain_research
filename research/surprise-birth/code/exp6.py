"""Experiment 6: a stimulus stopped coming and is nearly forgotten. It comes once more: does
the memory come back, and for how long?

    python research/surprise-birth/code/exp6.py --out OUT --seeds 4000 4064
    python research/surprise-birth/code/exp6.py --out OUT --check     # recompute from raw

Three pairs come so and so often, then stop, while other stimuli keep coming as in experiment
5. After a while they come once more, once each (``back``). Mixed with them come three pairs
that were never there before, once each too (``fresh``): what a single coming does by itself.
Then neither comes again. The cases:

many8   20 times each, back after 8 min: hardly told apart any more, their Sparks still there
few3    5 times each, back after 3 min: the same
gone    20 times each, back after 20 min in which nothing at all came: no Spark is left
many20  20 times each, back after 20 min with other stimuli: most of their Sparks are gone, but
        some have been kept by stimuli that are like theirs

Asked as in experiment 5: frozen copies of the life are given the cues, and 0.5 = forgotten.
The other stimuli pause for up to 1.7 s before each asking, so *when* it is asked shifts when
they come (alike for both forms and all pairs). With ``--free`` they come on their own, and it
is asked in the first pause after the minute: then asking changes nothing at all.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import gzip
import json
import subprocess
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import grow
import numpy as np
from exp3 import ARMS, TRIES
from exp5 import EPOCH_MS, LINE, MINUTE, SHARE_NEW, lengths, stimuli
from life import recall, told_apart
from reuse import Reusing
from run import ROOT, RULES, boot, give, seconds

# the forms of one seed share their noise, which takes longer to draw than a form to run
grow.kicks = functools.lru_cache(maxsize=2 * 64)(grow.kicks.__wrapped__)


@dataclass(frozen=True)
class Case:
    times: int  # how often each pair comes before it stops
    back: int  # minutes after the stop at which it comes once more
    ask: tuple[float, ...]  # minutes after the return
    held: float  # minutes over which ``held`` is the mean of told apart
    first: bool = True  # asked at the same minutes after the stop, too
    quiet: bool = False  # nothing comes between the stop and the return


CASES = {
    "many8": Case(20, 8, (0, 0.5, 1, 2, 3, 4, 5, 6, 7.75), 6),
    "few3": Case(5, 3, (0, 0.25, 0.5, 1, 1.5, 2, 2.75), 2),
    "gone": Case(20, 20, (0, 0.25, 0.5, 1, 1.5, 2), 2, first=False, quiet=True),
    "many20": Case(20, 20, (0, 0.5, 1, 2, 3, 4, 5, 6), 6, first=False),
}
FORMS = ("reuse", "own")
GROUPS: dict[str, tuple[int, ...]] = {"back": (0, 1, 2), "fresh": (3, 4, 5)}


def returned(
    args: tuple[int, tuple[str, ...], tuple[str, ...], int], free: bool = False
) -> list[dict[str, Any]]:
    seed, forms, cases, topology = args
    rows = []
    for name in cases:
        case = CASES[name]
        last = max(case.ask)
        pairs, _, stay, new = stimuli(seed, int(case.back + last) + 2)
        rng = np.random.default_rng([seed, 18])
        order = [k for _ in range(case.times) for k in rng.permutation(3).tolist()]
        waits = rng.integers(900, 1500, len(order)).tolist()
        again = rng.permutation(6).tolist()
        pauses = rng.integers(900, 1500, 6).tolist()
        start = 3000 + sum(waits) + 26 * len(order)
        back = start + case.back * MINUTE
        after = back + sum(pauses) + 26 * 6
        total = after + int(last * MINUTE) + 4000 * free
        for form in forms:
            birth, reuse = ARMS[form]
            life = Reusing(seed, birth, reuse, RULES["slow"], total, topology)
            draws = np.random.default_rng([seed, 19])

            def until(end: int, life: Reusing = life, rng: np.random.Generator = draws) -> None:
                """Other stimuli keep coming; none is under way when this returns."""
                while life.g.t < end:
                    k = (life.g.t - start) // EPOCH_MS  # noqa: B023
                    if free or life.g.t < end - 1700:
                        fresh, i = rng.random() < SHARE_NEW, int(rng.integers(3))
                        give(life, new[k] if fresh else stay[i], f"new{k}" if fresh else f"s{i}")  # noqa: B023
                        wait = int(rng.integers(900, 1500))
                        life.run(wait if free else min(wait, end - life.g.t))
                    else:
                        life.run(end - life.g.t)

            def ask(life: Reusing = life) -> dict[str, float]:
                hits = recall(life.g, [p[0] for p in pairs], TRIES, seed + 10**6)  # noqa: B023
                return {g: told_apart(hits, pairs, its) for g, its in GROUPS.items()}  # noqa: B023

            life.run(3000)
            for k, wait in zip(order, waits, strict=True):
                give(life, pairs[k], f"p{k}")
                life.run(wait)
            assert life.g.t == start
            row: dict[str, Any] = {"seed": seed, "case": name, "arm": form, "first": []}
            for at in case.ask if case.first else ():
                until(start + int(at * MINUTE))
                row["first"].append(ask()["back"])
            if case.quiet:
                life.run(back - life.g.t)
            until(back)
            row["before"] = ask()
            row["there"] = [any(s.label == f"p{k}" for s in life.at.values()) for k in range(6)]
            made = len(life.sparks)
            for k, wait in zip(again, pauses, strict=True):
                give(life, pairs[k], f"p{k}")
                life.run(wait)
            assert free or life.g.t == after
            again_from = life.g.t
            born = [s.label for s in life.sparks[made:]]
            row["born"] = [born.count(f"p{k}") for k in range(6)]
            row["then"] = {g: [] for g in GROUPS}
            for at in case.ask:
                until(again_from + int(at * MINUTE))
                for g, x in ask().items():
                    row["then"][g].append(x)
            row["max_hz"] = max(seconds(life.rate))
            rows.append(row)
    return rows


def area(x: np.ndarray, asked: np.ndarray, until: float) -> np.ndarray:
    at = asked <= until
    return np.trapezoid(x[:, at], asked[at], axis=1) / until


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in dict.fromkeys(r["case"] for r in rows):
        case = CASES[name]
        mine = [r for r in rows if r["case"] == name]
        asked = np.array(case.ask, float)
        base = ("fresh", "first") if case.first else ("fresh",)
        told: dict[str, np.ndarray] = {}
        s: dict[str, Any] = {"before": {}, "there": {}, "born": {}, "max_hz": {}}
        forms = list(dict.fromkeys(r["arm"] for r in mine))
        for f in forms:
            of = sorted((r for r in mine if r["arm"] == f), key=lambda r: r["seed"])
            if case.first:
                told[f"{f}_first"] = np.array([r["first"] for r in of], float)
            for g, its in GROUPS.items():
                told[f"{f}_{g}"] = np.array([r["then"][g] for r in of], float)
                s["before"][f"{f}_{g}"] = boot(np.array([r["before"][g] for r in of], float))
                # share of the pairs with a Spark of their own just before, and births
                s["there"][f"{f}_{g}"] = float(np.mean([r["there"][k] for r in of for k in its]))
                s["born"][f"{f}_{g}"] = float(np.mean([r["born"][k] for r in of for k in its]))
            s["max_hz"][f] = max(r["max_hz"] for r in of)
        held = {k: area(x, asked, case.held) for k, x in told.items()}
        s["held"] = {k: boot(v) for k, v in held.items()}
        for f in forms:
            for g in base:
                s["held"][f"{f}_back-{g}"] = boot(held[f"{f}_back"] - held[f"{f}_{g}"])
        if set(FORMS) <= set(forms):
            s["held"]["reuse-own_back"] = boot(held["reuse_back"] - held["own_back"])
            gain = {f: held[f"{f}_back"] - held[f"{f}_fresh"] for f in FORMS}
            s["held"]["reuse-own_back-fresh"] = boot(gain["reuse"] - gain["own"])
        against = [(f"{f}_back", f"{f}_{g}") for f in forms for g in base]
        s["minutes"] = lengths(told, asked, against)
        s["curve"] = {k: [round(float(v), 4) for v in x.mean(0)] for k, x in told.items()}
        out[name] = s
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[4000, 4064], help="first, last + 1")
    p.add_argument("--arms", nargs="+", choices=FORMS, default=list(FORMS))
    p.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--free", action="store_true", help="asking does not shift the other stimuli")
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
        work = [(x, tuple(a.arms), tuple(a.cases), a.topology) for x in seeds]
        for got in pool.imap(functools.partial(returned, free=a.free), work):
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
        "command": f"python research/surprise-birth/code/exp6.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} "
        f"--arms {' '.join(a.arms)} --cases {' '.join(a.cases)}{' --free' * a.free}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": a.arms, "rule": "slow", "topology": a.topology, "line": LINE, "tries": TRIES,
            "free": a.free,
            "cases": {n: vars(CASES[n]) for n in a.cases},
        },
        "metrics": metrics(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


def metrics(s: dict[str, Any]) -> dict[str, float]:
    return {
        f"{kind}__{case}__{k}": v[0] if isinstance(v, list) else v
        for case, q in s.items()
        for kind, x in q.items()
        if kind != "curve"
        for k, v in x.items()
    }


if __name__ == "__main__":
    main()
