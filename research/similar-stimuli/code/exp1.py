"""Experiment 1: a learned cue comes back a little different. Is it still recalled?

    python research/similar-stimuli/code/exp1.py --out OUT --part same --seeds 3000 3048
    python research/similar-stimuli/code/exp1.py --out OUT --part varied --seeds 3000 3048
    python research/similar-stimuli/code/exp1.py --out OUT --part long --seeds 3000 3008
    python research/similar-stimuli/code/exp1.py --out OUT --check     # recompute from raw

same: every cue is learned from comings that are all alike, then asked altered.
varied: every coming is altered; the same life with unaltered comings stands beside it.
long: the varied life for 30 minutes.
Seed s lives in wiring ``--wirings`` + s % 8: intervals are over wirings, not over seeds.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from collections.abc import Callable
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from near import (
    ALIKE,
    BEFORE,
    FAN,
    OWN,
    Alike,
    Birth,
    Fan,
    Touch,
    UseRule,
    alter,
    came,
    clean,
    replace,
    world,
)

ROOT = Path(__file__).resolve().parents[3]
RULE = UseRule(idle=0.03, forget=0.25)
UNITS, WIRINGS, TRIES = 128, 8, 10
ALONE_MS, GAP_MS = 3000, 1200
ARMS: dict[str, tuple[Birth, Fan]] = {
    "alike": (ALIKE, FAN),
    "own": (OWN, Fan()),
    "before": (BEFORE, Fan()),
    "never": (replace(BEFORE, when="never"), Fan()),
    "no_side": (ALIKE, replace(FAN, side=0.0)),
    "no_echo": (ALIKE, replace(FAN, echo=0.0)),
    "no_rival": (ALIKE, replace(FAN, rival=0.0)),
}
KINDS = ("clean", "drop1", "drop2", "shift1", "shift2", "shift3", "far1", "spread1", "spread2",
         "spread4", "spread8", "weak2", "weak1.2", "weak0.9")  # fmt: skip
SMALL = ("drop1", "shift1", "shift3", "spread2")  # the plan's four small changes
VARIED = ("clean", "drop1", "shift1", "shift3", "spread2", "weak2")  # how it comes in a varied life
UNSEEN = ("shift2", "far1", "spread4", "spread8")  # never came in a varied life
LATE = ("spread1", "spread2", "spread4", "spread8")
PARTS: dict[str, tuple[tuple[str, ...], int]] = {  # arms, comings of each pair
    "same": (tuple(ARMS), 8),
    "varied": (("alike", "own", "before", "never"), 24),
    "long": (("alike", "own", "never"), 360),
}


def build(seed: int, arm: str, total_ms: int, topology: int) -> Alike:
    birth, fan = ARMS[arm]
    return Alike(seed, birth, fan, RULE, total_ms, topology)


def live(seed: int, arm: str, topology: int, comings: int, varied: bool,
         build: Callable[..., Alike] = build) -> tuple[dict[str, Any], Alike]:  # fmt: skip
    rng = np.random.default_rng([seed, 31])
    cues, rests, foils = world(rng)
    asked = [(k, i, alter(k, cues[i], rng)) for i in range(4) for k in KINDS]
    asked += [("foil", -1, clean(x)) for x in foils] + [("none", -1, Touch((), ()))]
    order = [int(i) for _ in range(comings) for i in rng.permutation(4)]
    how = [str(rng.choice(VARIED)) if varied else "clean" for _ in order]
    given = [alter(k, cues[i], rng) for k, i in zip(how, order, strict=True)]
    life = build(seed, arm, ALONE_MS + len(order) * (GAP_MS + 40) + 1000, topology)
    life.run(ALONE_MS)
    for i, x in zip(order, given, strict=True):
        life.give(x, rests[i], str(i))
        life.run(GAP_MS)
    hits, late = came(life, [x for _, _, x in asked], rests, TRIES, seed + 10**6)
    hz = np.array(life.rate[: len(life.rate) // 10 * 10]).reshape(-1, 10).sum(1) / UNITS
    row = {
        "seed": seed, "arm": arm, "topology": topology, "varied": varied,
        "cues": cues, "rests": rests,
        "hits": [[k, i, h] for (k, i, _), h in zip(asked, hits.tolist(), strict=True)],
        "late": [[k, i, h] for (k, i, x), h in zip(asked, late.tolist(), strict=True) if x.span],
        "alive": life.alive, "births": [[s.t, s.label, s.died] for s in life.sparks],
        "hz": [round(float(hz.mean()), 3), round(float(hz.max()), 3)],
    }  # fmt: skip
    return row, life


def job(args: tuple[Any, ...]) -> dict[str, Any]:
    return live(*args)[0]


def measure(r: dict[str, Any], part: str) -> dict[str, float]:
    """One life, as shares of tries."""
    q: dict[str, float] = {}
    by: dict[str, list[tuple[int, list[int]]]] = {}
    for kind, i, h in r["hits"]:
        by.setdefault(kind, []).append((i, h))
    for kind in KINDS:  # cues 0 and 1, which have no twin
        mine = [(h[i], sum(h) - h[i]) for i, h in by[kind] if i in (0, 1)]
        q[f"right_{kind}"] = float(np.mean([a for a, _ in mine])) / TRIES
        q[f"wrong_{kind}"] = float(np.mean([b for _, b in mine])) / 3 / TRIES
    for kind in LATE:  # for reference: waiting longer for a cue that takes longer to come
        mine = [(h[i], sum(h) - h[i]) for k, i, h in r["late"] if k == kind and i in (0, 1)]
        q[f"right_{kind}_late"] = float(np.mean([a for a, _ in mine])) / TRIES
        q[f"wrong_{kind}_late"] = float(np.mean([b for _, b in mine])) / 3 / TRIES
    for name, kinds in (("small", SMALL), ("unseen", UNSEEN)):
        for x in ("right", "wrong"):
            q[f"{x}_{name}"] = float(np.mean([q[f"{x}_{k}"] for k in kinds]))
    q["foil"] = float(np.mean([np.mean(h) for _, h in by["foil"]])) / TRIES
    q["none"] = float(np.mean(by["none"][0][1])) / TRIES
    twins = [(h[i], h[5 - i]) for i, h in by["clean"] if i in (2, 3)]
    q["twin_right"] = float(np.mean([a for a, _ in twins])) / TRIES
    q["twin_wrong"] = float(np.mean([b for _, b in twins])) / TRIES
    q["births"], q["alive_end"] = float(len(r["births"])), float(np.mean(r["alive"][-5:]))
    q["hz"], q["max_hz"] = r["hz"]
    if part == "long":
        q["alive_10to15"] = float(np.mean(r["alive"][600:900]))
        q["alive_last5"] = float(np.mean(r["alive"][-300:]))
        q["alive_most"] = float(max(r["alive"]))
        q["births_last10"] = float(sum(t > (len(r["alive"]) - 600) * 1000 for t, *_ in r["births"]))
    return q


def boot(x: np.ndarray) -> list[float]:
    """Mean over wirings and its 95% bootstrap interval."""
    rng = np.random.default_rng(0)
    means = x[rng.integers(len(x), size=(4000, len(x)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(v), 4) for v in (x.mean(), lo, hi)]


def count(rows: list[dict[str, Any]], part: str, me: str = "alike",
          measure: Callable[..., dict[str, float]] = measure) -> dict[str, Any]:  # fmt: skip
    cell: dict[str, dict[int, list[dict[str, float]]]] = {}
    for r in rows:
        name = r["arm"] + ("" if r["varied"] or part == "same" else "_clean")
        cell.setdefault(name, {}).setdefault(r["topology"], []).append(measure(r, part))
    mean = {
        a: {k: np.array([np.mean([q[k] for q in w[t]]) for t in sorted(w)]) for k in w[min(w)][0]}
        for a, w in cell.items()
    }
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in mean.items()}
    for a, w in cell.items():
        most = [q for lives in w.values() for q in lives]
        s[a]["hz_ever_most"] = max(q["max_hz"] for q in most)
        if part == "long":
            s[a]["alive_ever_most"] = max(q["alive_most"] for q in most)
        if a != me:
            s[f"{me}-{a}"] = {k: boot(mean[me][k] - v) for k, v in mean[a].items()}
    return s


def flat(s: dict[str, Any]) -> dict[str, float]:
    return {
        f"{k}__{group}": v[0] if isinstance(v, list) else v
        for group, q in s.items()
        for k, v in q.items()
    }


def load(folder: Path) -> list[dict[str, Any]]:
    with gzip.open(folder / "raw.jsonl.gz", "rt") as f:
        return [json.loads(x) for x in f]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="same")
    p.add_argument("--seeds", type=int, nargs=2, default=[3000, 3048], help="first, last + 1")
    p.add_argument("--wirings", type=int, default=301, help="the first of the eight")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    if a.check:
        part = json.loads((a.out / "result.json").read_text())["config"]["part"]
        again = json.loads(json.dumps(count(load(a.out), part)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms, comings = PARTS[a.part]
    ways = {"same": (False,), "varied": (True, False), "long": (True,)}[a.part]
    seeds = list(range(*a.seeds))
    todo = [
        (s, arm, a.wirings + s % WIRINGS, comings, v) for s in seeds for v in ways for arm in arms
    ]
    a.out.mkdir(parents=True, exist_ok=True)
    with Pool(a.jobs) as pool:
        rows = pool.map(job, todo, chunksize=1)
    with gzip.open(a.out / "raw.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(count(load(a.out), a.part)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    config = {
        "part": a.part,
        "arms": {x: {"birth": vars(ARMS[x][0]), "fan": vars(ARMS[x][1])} for x in arms},
        "wirings": sorted({t for _, _, t, _, _ in todo}),
        "comings": comings,
    }
    write_result("exp1.py", a, seeds, config, summary)


def write_result(script: str, a: argparse.Namespace, seeds: list[int], config: dict[str, Any],
                 summary: dict[str, Any]) -> None:  # fmt: skip
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "similar-stimuli",
        "agent": "claude-duet",
        "command": f"python research/similar-stimuli/code/{script} --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --wirings {a.wirings}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": config,
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
