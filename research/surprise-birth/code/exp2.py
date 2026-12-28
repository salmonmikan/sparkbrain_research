"""Experiment 2: units that fire only on their own cue, and the 30-minute lines again.

    python research/surprise-birth/code/exp2.py --out OUT --part short --seeds 2000 2048
    python research/surprise-birth/code/exp2.py --out OUT --part long --seeds 2000 2024
    python research/surprise-birth/code/exp2.py --out OUT --check     # recompute from raw

The lives are those of experiment 1 (run.py, long.py). What is new is the born unit: it needs
all its inputs, together, and it counts as already joining a pair only if every place is its own.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from collections.abc import Callable
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from life import CURRENT, Birth, Life, Pair, recall, told_apart
from long import through
from run import (
    ROOT,
    RULES,
    RUNAWAY_HZ,
    analyse,
    as_many,
    boot,
    flat,
    live,
    matched,
    seconds,
)

BEFORE = Birth()  # experiment 1's
OWN = replace(BEFORE, reach=1.4, fade=4.0, same="all")
ARMS = {
    "own": OWN,
    "before": BEFORE,
    "never": replace(BEFORE, when="never"),
    "quiet": OWN,  # the same life without the new pairs
    "once": replace(OWN, when="every", once=True),  # surprise not measured
    "only_fire": replace(OWN, same="most"),  # only the firing is changed
    "only_same": replace(BEFORE, same="all"),  # only what counts as the same pair
}
SHORT = ("own", "before", "never", "quiet", "picked", "moment")
LONG = ("own", "before", "never", "picked")
BLOCK_MS = 300_000


def short(args: tuple[int, tuple[str, ...], str, int, int]) -> list[dict[str, Any]]:
    seed, arms, rule, topology, _ = args
    rows: list[dict[str, Any]] = []
    for arm in arms:
        if arm == "picked":
            row = as_many(seed, rows[0], replace(OWN, when="picked"), RULES[rule], topology)
        elif arm == "moment":
            at = matched(seed, rows[0], "moment").at
            row = live(seed, replace(OWN, when="moment", at=at), RULES[rule], topology)
        else:
            row = live(seed, ARMS[arm], RULES[rule], topology, news=arm != "quiet")
        rows.append({"seed": seed, "arm": arm, **row})
    return rows


def blind(seed: int, model: Life) -> Birth:
    """As many births as ``model`` had in every 5 minutes, at touches drawn blindly."""
    rng = np.random.default_rng([seed, 9])
    t = np.array([e["t"] for e in model.touches])
    born = np.array([s.t for s in model.sparks])
    at: list[int] = []
    for lo in range(0, int(t[-1]) + 1, BLOCK_MS):
        n = int(((born >= lo) & (born < lo + BLOCK_MS)).sum())
        second = np.arange(1, len(t), 2)  # those that had something just before them
        here = second[(t[second] >= lo) & (t[second] < lo + BLOCK_MS)]
        at += rng.choice(here, n, replace=False).tolist()
    return replace(OWN, when="picked", owe=True, twin=True, at=tuple(sorted(at)))


def answers(life: Life, cues: list[tuple[int, ...]], tries: int, seed: int) -> np.ndarray:
    """Touch only a cue, on a frozen copy: how often each born unit fires within 12 ms."""
    out = np.zeros((len(cues), len(life.at)))
    for k in range(tries):
        for i, cue in enumerate(cues):
            twin = life.g.frozen(int(np.random.SeedSequence([seed, k]).generate_state(1)[0]), 212)
            twin.run(200)
            twin.inject([(0, r, CURRENT) for r in cue])
            _, u, _ = twin.run(12)
            out[i] += np.isin(list(life.at), u)
    return out / tries


def read(life: Life, old: list[Pair], new: list[Pair], seed: int) -> dict[str, Any]:
    asked = old + new[-3:]
    cues = [p[0] for p in asked]

    def memory(g: Any) -> list[float]:
        hits = recall(g, cues, 12, seed + 10**6)
        return [told_apart(hits, asked, x) for x in ((0, 1, 2), (3, 4, 5))]

    came: dict[str, int] = {}
    for e in life.touches:
        came[e["label"]] = came.get(e["label"], 0) + 1
    says = answers(life, cues[:3], 12, seed + 10**6)
    mine = np.array([[s.label == f"old{i}" for s in life.at.values()] for i in range(3)])
    row: dict[str, Any] = {
        "t": life.g.t,
        "alive": life.alive,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
        "to_own": says[mine].tolist() if len(life.at) else [],
        "to_other": says[~mine].tolist() if len(life.at) else [],
        "per_coming": [
            len(s.fired) / came[s.label] for s in life.at.values() if s.label.startswith("old")
        ],
    }
    row["old"], row["last"] = memory(life.g)
    if life.at:  # the same life, and only for the question its units fire as the others do
        twin = life.g.frozen(0, 1000)
        for u in life.at:
            twin.retune(u, OWN.threshold, OWN.fade, OWN.reach / life.birth.reach)
        row["old_retuned"], row["last_retuned"] = memory(twin)
    return row


def long(args: tuple[int, tuple[str, ...], str, int, int]) -> list[dict[str, Any]]:
    seed, arms, rule, topology, minutes = args
    rows, model = [], None
    for arm in arms:
        if arm == "picked":
            assert model is not None, "own must come first"
            birth = blind(seed, model)
        else:
            birth = ARMS[arm]
        life, old, new = through(seed, birth, RULES[rule], topology, minutes)
        if arm == "own":
            model = life
        if arm == "picked":
            assert model is not None
            assert len(life.sparks) == len(model.sparks), f"seed {seed}: births differ"
        rows.append({"seed": seed, "arm": arm, **read(life, old, new, seed)})
    return rows


def others(row: dict[str, Any]) -> list[float]:
    """Of ``to_other``, only the units born for an old pair, asked with another old pair's cue."""
    here = [label for _, label, died, _ in row["births"] if died is None]  # as in to_other
    asked = [label for i in range(3) for label in here if label != f"old{i}"]
    assert len(asked) == len(row["to_other"])
    return [x for x, label in zip(row["to_other"], asked, strict=True) if label.startswith("old")]


def count_long(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [{**r, "to_other": others(r)} for r in rows]
    q: dict[str, dict[str, np.ndarray]] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = sorted((r for r in rows if r["arm"] == arm), key=lambda r: r["seed"])
        alive = np.array([r["alive"] for r in mine], float)
        hz = np.array([r["hz"] for r in mine])
        q[arm] = {
            "old": np.array([r["old"] for r in mine]),
            "last": np.array([r["last"] for r in mine]),
            "alive_10to15": alive[:, 600:900].mean(1),
            "alive_last5": alive[:, -300:].mean(1),
            "alive_most": alive.max(1),
            "births": np.array([len(r["births"]) for r in mine], float),
            "hz": hz.mean(1),
            "max_hz": hz.max(1),
        }
        if mine[0]["births"]:
            q[arm] |= {
                k: np.array([np.mean(r[k]) if r[k] else np.nan for r in mine])
                for k in ("to_own", "to_other", "per_coming")
            }
            q[arm]["retuned-as_is"] = np.array([r["old_retuned"] - r["old"] for r in mine])
            q[arm]["old_alive"] = np.array([len(r["per_coming"]) for r in mine], float)
    s: dict[str, Any] = {a: {k: boot(v[~np.isnan(v)]) for k, v in x.items()} for a, x in q.items()}
    for arm in q:
        s[arm]["alive_ever_most"] = float(q[arm]["alive_most"].max())
        s[arm]["hz_ever_most"] = float(q[arm]["max_hz"].max())
        if arm != "own" and "own" in q:
            s[f"own-{arm}"] = {k: boot(q["own"][k] - q[arm][k]) for k in ("old", "last", "hz")}
    return s


def count_short(rows: list[dict[str, Any]]) -> dict[str, Any]:
    named = [{**r, "arm": "surprise" if r["arm"] == "own" else r["arm"]} for r in rows]
    s = analyse(named)
    return {k.replace("surprise", "own"): v for k, v in s.items()}


Part = tuple[Callable[..., Any], Callable[..., Any], tuple[str, ...]]
PARTS: dict[str, Part] = {"short": (short, count_short, SHORT), "long": (long, count_long, LONG)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=PARTS, default="long")
    p.add_argument("--seeds", type=int, nargs=2, default=[2000, 2024], help="first, last + 1")
    p.add_argument("--arms", nargs="*", help="own first")
    p.add_argument("--rule", choices=RULES, default="slow")
    p.add_argument("--topology", type=int, default=41)
    p.add_argument("--minutes", type=int, default=30)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    p.add_argument("--recount", action="store_true", help="count the raw rows again and save")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check or a.recount:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = PARTS["long" if "alive" in rows[0] else "short"][1](rows)
        if a.recount:
            (a.out / "summary.json").write_text(json.dumps(again, indent=1) + "\n")
            result = json.loads((a.out / "result.json").read_text())
            result["metrics"] = flat(json.loads(json.dumps(again)))
            (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
            return
        if json.loads(json.dumps(again)) != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    work, count, arms = PARTS[a.part]
    arms = tuple(a.arms or arms)
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(work, [(x, arms, a.rule, a.topology, a.minutes) for x in seeds]):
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
        "command": f"python research/surprise-birth/code/exp2.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --rule {a.rule} --topology {a.topology} "
        f"--minutes {a.minutes} --arms {' '.join(arms)}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "arms": arms,
            "rule": a.rule,
            "topology": a.topology,
            "minutes": a.minutes,
            "birth": vars(OWN),
            "runaway_hz": RUNAWAY_HZ,
        },
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
