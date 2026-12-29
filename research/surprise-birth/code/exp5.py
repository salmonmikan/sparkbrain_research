"""Experiment 5: how long is a stimulus remembered after it has stopped coming, when Sparks
are reused and when they are not?

    python research/surprise-birth/code/exp5.py --out OUT --seeds 3600 3664
    python research/surprise-birth/code/exp5.py --out OUT --check     # recompute from raw

Six pairs come, three of them 5 times each (few) and three 20 times each (many), all mixed.
Then they never come again. What follows is one of two:

busy    other stimuli keep coming as in experiment 4: three pairs that stay, and a new one
        every 30 s
quiet   nothing comes at all

On the way, frozen copies of the life are given the cues of the six pairs, so asking changes
nothing. ``few`` and ``many`` tell apart, as before, whether what followed comes after its own
cue rather than another's (0.5 = forgotten). How long they are remembered is the time at which
the mean over lives falls below ``LINE``.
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
from life import FEW, Pair, draw, recall, told_apart
from reuse import Reusing
from run import ROOT, RULES, boot, give, seconds

# the forms of one seed share their noise, which takes longer to draw than a form to run
grow.kicks = functools.lru_cache(maxsize=2 * 64)(grow.kicks.__wrapped__)

FORMS = ("reuse", "own", "never")
AFTER = ("busy", "quiet")
TIMES = {"few": 5, "many": 20}  # how often each pair comes before it stops
GROUPS: dict[str, tuple[int, ...]] = {"few": (0, 1, 2), "many": (3, 4, 5)}
ASK = (0, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30)  # minutes after the stop
LINE = 0.75  # half way between forgotten and certain
HELD = {"few": 4, "many": 15}  # minutes over which ``held`` is the mean of told apart
LATE = 20  # from here on, ``late`` is the mean of what was asked
SHARE_NEW = 0.3
MINUTE, EPOCH_MS = 60_000, 30_000


def stimuli(seed: int, minutes: int) -> tuple[list[Pair], list[int], list[Pair], list[Pair]]:
    """The six pairs, the order they come in, the three that take over, and the new ones."""
    rng = np.random.default_rng([seed, 15])
    halves = rng.permutation(16).reshape(2, 8)
    pairs = list(zip(draw(rng, halves[0], 6), draw(rng, halves[1], 6), strict=True))

    def other() -> Pair:
        while True:
            cue, rest = (tuple(sorted(rng.choice(h, FEW, replace=False).tolist())) for h in halves)
            if (cue, rest) not in pairs:
                return cue, rest

    often = [TIMES[g] - 1 for g in GROUPS for _ in range(3)]
    order = rng.permutation(np.repeat(range(6), often)).tolist() + rng.permutation(6).tolist()
    stay = [other() for _ in range(3)]
    return pairs, order, stay, [other() for _ in range(minutes * MINUTE // EPOCH_MS)]


def stopped(args: tuple[int, tuple[str, ...], tuple[str, ...], int, int]) -> list[dict[str, Any]]:
    seed, forms, afters, topology, minutes = args
    pairs, order, stay, new = stimuli(seed, minutes)
    waits = np.random.default_rng([seed, 16]).integers(900, 1500, len(order)).tolist()
    start = 3000 + sum(waits) + 26 * len(order)
    rows = []
    for after in afters:
        for name in forms:
            birth, reuse = ARMS[name]
            life = Reusing(seed, birth, reuse, RULES["slow"], start + minutes * MINUTE, topology)
            life.run(3000)
            for k, wait in zip(order, waits, strict=True):
                give(life, pairs[k], f"p{k}")
                life.run(wait)
            assert life.g.t == start
            rng = np.random.default_rng([seed, 17])
            told: dict[str, list[float]] = {g: [] for g in GROUPS}
            for at in (x for x in ASK if x <= minutes):
                while life.g.t < start + int(at * MINUTE):
                    k = (life.g.t - start) // EPOCH_MS
                    end = start + (k + 1) * EPOCH_MS
                    while after == "busy" and life.g.t < end - 1700:
                        fresh, i = rng.random() < SHARE_NEW, int(rng.integers(3))
                        give(life, new[k] if fresh else stay[i], f"new{k}" if fresh else f"s{i}")
                        life.run(int(rng.integers(900, 1500)))
                    life.run(end - life.g.t)
                hits = recall(life.g, [p[0] for p in pairs], TRIES, seed + 10**6)
                for g, its in GROUPS.items():
                    told[g].append(told_apart(hits, pairs, its))
            row = {"seed": seed, "arm": name, "after": after, "told": told}
            # the last of its Sparks to go, in minutes after the stop; null = it is still there
            row["gone"] = [last_of(life, f"p{k}", start) for k in range(6)]
            row["alive"] = life.alive[::60]
            row["max_hz"] = max(seconds(life.rate))
            rows.append(row)
    return rows


def last_of(life: Reusing, label: str, start: int) -> float | None:
    died = [s.died for s in life.sparks if s.label == label]
    if any(x is None for x in died):
        return None
    return round((max(x for x in died if x is not None) - start) / MINUTE, 3) if died else 0.0


def crossing(curve: np.ndarray, asked: np.ndarray) -> float:
    """Minutes until the curve falls below ``LINE`` and is below it at the next asking too;
    the last asking if it never does."""
    low = curve < LINE
    for i in range(len(curve)):
        if low[i] and (i + 1 == len(curve) or low[i + 1]):
            if i == 0:
                return 0.0
            a, b = curve[i - 1], curve[i]
            part = (a - LINE) / (a - b) if a > b else 1.0
            return float(asked[i - 1] + min(max(part, 0.0), 1.0) * (asked[i] - asked[i - 1]))
    return float(asked[-1])


def lengths(
    told: dict[str, np.ndarray], asked: np.ndarray, pairs: list[tuple[str, str]], draws: int = 2000
) -> dict[str, Any]:
    """How long each row of ``told`` is remembered, and how the ``pairs`` of them compare. The
    same lives are drawn again for every one, since those of one seed share stimuli and noise."""
    n = len(next(iter(told.values())))
    picks = np.random.default_rng(0).integers(n, size=(draws, n))
    point = {f: crossing(x.mean(0), asked) for f, x in told.items()}
    drawn = {f: np.array([crossing(x[p].mean(0), asked) for p in picks]) for f, x in told.items()}

    def ends(x: np.ndarray) -> list[float]:
        return [float(v) for v in np.quantile(x, [0.025, 0.975])]

    out: dict[str, Any] = {f: [point[f], *ends(drawn[f])] for f in told}
    for x, y in pairs:
        if x in told and y in told:
            out[f"{x}-{y}"] = [point[x] - point[y], *ends(drawn[x] - drawn[y])]
            ratio = np.maximum(drawn[x], 0.1) / np.maximum(drawn[y], 0.1)
            out[f"{x}/{y}"] = [max(point[x], 0.1) / max(point[y], 0.1), *ends(ratio)]
    return out


def held(told: dict[str, np.ndarray], asked: np.ndarray) -> dict[str, Any]:
    """Told apart, on average over the first minutes after the stop, and reuse against own. A
    group whose minutes were not all asked about is left out."""
    q = {}
    for k, x in told.items():
        until = HELD[k.split("_")[1]]
        if asked[-1] < until:
            continue
        at = asked <= until
        q[k] = np.trapezoid(x[:, at], asked[at], axis=1) / until
    out = {k: boot(v) for k, v in q.items()}
    for g in GROUPS:
        if f"own_{g}" in q and f"reuse_{g}" in q:
            out[f"reuse-own_{g}"] = boot(q[f"reuse_{g}"] - q[f"own_{g}"])
    return out


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for after in dict.fromkeys(r["after"] for r in rows):
        mine = [r for r in rows if r["after"] == after]
        forms = list(dict.fromkeys(r["arm"] for r in mine))
        of = {f: sorted((r for r in mine if r["arm"] == f), key=lambda r: r["seed"]) for f in forms}
        told = {
            f"{f}_{g}": np.array([r["told"][g] for r in of[f]], float)
            for f in forms
            for g in GROUPS
        }
        asked = np.array(ASK[: next(iter(told.values())).shape[1]], float)
        late = asked >= LATE
        against = [(f"reuse_{g}", f"{f}_{g}") for f in forms if f != "reuse" for g in GROUPS]
        s: dict[str, Any] = {
            "minutes": lengths(told, asked, against + [(f"{f}_many", f"{f}_few") for f in forms]),
            "held": held(told, asked),
            "at_stop": {k: boot(x[:, 0]) for k, x in told.items()},
            "late": {k: boot(x[:, late].mean(1)) for k, x in told.items()} if late.any() else {},
            "curve": {k: [round(float(v), 4) for v in x.mean(0)] for k, x in told.items()},
            # the count is kept once a minute, so this is from somewhere in the last minute
            "alive_last_minute": {
                f: boot(np.array([r["alive"][-1] for r in of[f]], float)) for f in forms
            },
            "max_hz": {f: max(r["max_hz"] for r in of[f]) for f in forms},
        }
        # the median pair: minutes after the stop at which the last of its Sparks went
        s["gone"] = {
            f"{f}_{g}": float(np.median([
                asked[-1] if r["gone"][k] is None else r["gone"][k] for r in of[f] for k in its
            ]))
            for f in forms for g, its in GROUPS.items()
        }  # fmt: skip
        out[after] = s
    return out


def flat(s: dict[str, Any]) -> dict[str, float]:
    return {
        f"{kind}__{after}__{k}": v[0] if isinstance(v, list) else v
        for after, q in s.items()
        for kind, x in q.items()
        if kind != "curve"
        for k, v in x.items()
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs=2, default=[3600, 3664], help="first, last + 1")
    p.add_argument("--arms", nargs="+", choices=FORMS, default=list(FORMS))
    p.add_argument("--after", nargs="+", choices=AFTER, default=list(AFTER))
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--minutes", type=int, default=30)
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
        work = [(x, tuple(a.arms), tuple(a.after), a.topology, a.minutes) for x in seeds]
        for got in pool.imap(stopped, work):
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
        "command": f"python research/surprise-birth/code/exp5.py --out {where} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --topology {a.topology} --minutes {a.minutes} "
        f"--arms {' '.join(a.arms)} --after {' '.join(a.after)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": a.arms, "after": a.after, "rule": "slow", "topology": a.topology,
            "minutes": a.minutes, "times": TIMES, "asked": ASK, "line": LINE, "held": HELD,
            "late": LATE, "tries": TRIES,
        },
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }  # fmt: skip
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
