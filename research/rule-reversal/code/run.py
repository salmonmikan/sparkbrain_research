"""Experiment 1: a rule changes and changes back. What is remembered of the old and the new?

    python research/rule-reversal/code/run.py --out OUT --part long --seeds 3000 3024
    python research/rule-reversal/code/run.py --out OUT --check      # recompute from raw

A life: 3 s alone, then phases. In phase X each of three cues is followed by its old rest, in
phase Y by its new one, in phase - by nothing at all (the cue does not come either). The
three cues come in turn, in an order drawn anew every round. Every seed has its own wiring.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import subprocess
from dataclasses import asdict, dataclass, replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from turn import GAP, GROUPS, OWN, Turning, Way, lead, recall, stimuli, told_apart

ROOT = Path(__file__).resolve().parents[3]
TRIES = 12
SPLIT = 128
FADING = (16, 32, 48, 64)  # rounds of phase 2, 1 to 4 minutes, in the brief part
NEVER = Way(replace(OWN, when="never"))


@dataclass(frozen=True)
class Arm:
    way: Way = Way()
    middle: str = "Y"  # what the second phase holds


ARMS = {
    "own": Arm(),
    "overwrite": Arm(Way(one="overwrite")),
    "add": Arm(Way(one="add")),
    "never": Arm(NEVER),
    "gone": Arm(middle="-"),
    "stay": Arm(middle="X"),
    "doubt": Arm(Way(doubt=0.3)),
}


@dataclass(frozen=True)
class Plan:
    phases: tuple[tuple[str, int], ...]  # kind (M = the arm's middle), rounds
    tests: tuple[int, ...]  # after how many rounds of a phase memory is read (its end too)
    arms: tuple[str, ...]


PLANS = {
    "long": Plan((("X", 160), ("M", 160), ("X", 160)), (0, 1, 2, 3, 8, 32),
                 ("own", "overwrite", "add", "never", "gone", "doubt")),
    "brief": Plan((("X", 8), ("M", 160), ("X", 8)), (0, 1, 2, 3, 8, 16, 32, 48, 64, 96),
                  ("own", "overwrite", "never", "gone", "stay")),
    "flips": Plan((("X", 8), ("Y", 8)) * 8, (), ("own", "overwrite", "doubt")),
}  # fmt: skip


def seconds(per_100ms: list[int]) -> list[float]:
    n = len(per_100ms) // 10 * 10
    return np.round(np.array(per_100ms[:n]).reshape(-1, 10).sum(1) / SPLIT, 2).tolist()


def live(seed: int, name: str, plan: Plan, topology: int) -> dict[str, Any]:
    arm, pairs = ARMS[name], stimuli(seed)
    rng = np.random.default_rng([seed, 22])
    rounds = sum(n for _, n in plan.phases)
    order = [rng.permutation(3).tolist() for _ in range(rounds)]
    waits = rng.integers(900, 1500, (rounds, 3))
    total = 3000 + int(waits.sum()) + rounds * 3 * (GAP + 2)
    life = Turning(seed, arm.way, total, topology)
    tests: list[dict[str, Any]] = []

    def test(phase: int, seen: int) -> None:
        hits = recall(life.g, [p[0] for p in pairs[:3]], TRIES, seed + 10**6)
        tests.append({"phase": phase, "rounds": seen, "t": life.g.t, "alive": len(life.at),
                      "born": len(life.sparks),
                      "hits": np.rint(hits * TRIES).astype(int).tolist()})  # fmt: skip

    life.run(3000)
    k = 0
    for phase, (kind, n) in enumerate(plan.phases):
        kind = arm.middle if kind == "M" else kind
        for seen in range(n):
            if seen in plan.tests:
                test(phase, seen)
            for i, wait in zip(order[k], waits[k].tolist(), strict=True):
                if kind == "-":
                    life.run(GAP + 2)
                else:
                    cue, rest = pairs[i + 3 * (kind == "Y")]
                    life.touch(cue, f"{kind}{i}:cue")
                    life.run(GAP - 2)
                    life.touch(rest, f"{kind}{i}")
                life.run(wait)
            k += 1
        test(phase, n)
    return {
        "topology": topology,
        "pairs": pairs,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where)} for a in arms]


# -- numbers -------------------------------------------------------------------------


def boot(x: np.ndarray) -> list[float]:
    """Mean over seeds and its 95% bootstrap interval."""
    rng = np.random.default_rng(0)
    means = x[rng.integers(len(x), size=(4000, len(x)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return [round(float(v), 4) for v in (x.mean(), lo, hi)]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """One number each, for one life. old_2_8 = the old rests, read in phase 2 after 8 rounds."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    q: dict[str, float] = {}
    last = max(t["phase"] for t in row["tests"])
    for t in row["tests"]:
        hits = np.array(t["hits"], float) / TRIES
        hits = np.vstack([hits, hits])  # rows 3-5 have the cues of rows 0-2
        at = f"{t['phase'] + 1}_{t['rounds']}"
        q[f"old_{at}"] = told_apart(hits, pairs, GROUPS[0])
        q[f"new_{at}"] = told_apart(hits, pairs, GROUPS[1])
        q[f"newfirst_{at}"] = lead(hits, pairs, GROUPS[1], GROUPS[0])
        q[f"alive_{at}"] = t["alive"]
        q[f"born_{at}"] = t["born"]
    for phase, name in ((0, "old_1"), (last, f"old_{last + 1}")):
        curve = [(t["rounds"], q[f"old_{phase + 1}_{t['rounds']}"])
                 for t in row["tests"] if t["phase"] == phase]  # fmt: skip
        # rounds until the old rests are told apart (0.75 or more); not once = the last + 1
        q[f"rounds_{name}"] = next((r for r, v in curve if v >= 0.75), curve[-1][0] + 1)
    q["fewer_rounds"] = q["rounds_old_1"] - q.get("rounds_old_3", q["rounds_old_1"])
    if all(f"old_2_{r}" in q for r in FADING):
        q["old_fading"] = float(np.mean([q[f"old_2_{r}"] for r in FADING]))
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


def analyse(rows: list[dict[str, Any]], quantities: Any = quantities) -> dict[str, Any]:
    t: dict[str, dict[str, np.ndarray]] = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        mine = [quantities(r) for r in sorted(rows, key=lambda r: r["seed"]) if r["arm"] == arm]
        t[arm] = {k: np.array([m[k] for m in mine], float) for k in mine[0]}
    s: dict[str, Any] = {a: {k: boot(v) for k, v in q.items()} for a, q in t.items()}
    for arm in t:
        s[arm]["max_hz_ever"] = float(t[arm]["max_hz"].max())
        if arm != "own" and "own" in t:
            s[f"own-{arm}"] = {k: boot(t["own"][k] - v) for k, v in t[arm].items() if k in t["own"]}
    return s


def flat(s: dict[str, Any]) -> dict[str, float]:
    return {f"{k}__{g}": v[0] if isinstance(v, list) else v
            for g, q in s.items() for k, v in q.items()}  # fmt: skip


def main(doc: Any, arms_: dict[str, Any], plans: dict[str, Any], job: Any, quantities: Any,
         script: str = "run") -> None:  # fmt: skip
    """The command line both experiments share."""
    p = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--part", choices=plans, default="long")
    p.add_argument("--seeds", type=int, nargs=2, default=[3000, 3024], help="first, last + 1")
    p.add_argument("--arms", nargs="*", choices=arms_)
    p.add_argument("--topology", type=int, help="one wiring for all (default: the seed)")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--check", action="store_true", help="recompute summary.json from the raw rows")
    a = p.parse_args()
    raw_file = a.out / "raw.jsonl.gz"
    if a.check:
        with gzip.open(raw_file, "rt") as f:
            rows = [json.loads(x) for x in f]
        again = json.loads(json.dumps(analyse(rows, quantities)))
        if again != json.loads((a.out / "summary.json").read_text()):
            raise SystemExit("summary.json does not match the raw rows")
        print("summary.json matches the raw rows")
        return
    arms = tuple(a.arms or plans[a.part].arms)
    seeds = list(range(*a.seeds))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    with Pool(a.jobs) as pool:
        for got in pool.imap(job, [(x, arms, a.part, a.topology) for x in seeds]):
            rows += got
            print(f"seed {got[0]['seed']} done", flush=True)
    with gzip.open(raw_file, "wt") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    summary = json.loads(json.dumps(analyse(json.loads(json.dumps(rows)), quantities)))
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    git = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    full = a.out.resolve()
    where = str(full.relative_to(ROOT)) if full.is_relative_to(ROOT) else str(full)
    wiring = "" if a.topology is None else f" --topology {a.topology}"
    result = {
        "schema": "sparkbrain-result/1",
        "theme": "rule-reversal",
        "agent": "claude-duet",
        "command": f"python research/rule-reversal/code/{script}.py --out {where} --part {a.part} "
        f"--seeds {a.seeds[0]} {a.seeds[1]} --arms {' '.join(arms)}{wiring}",
        "commit": commit or "unknown",
        "seeds": seeds,
        "config": {
            "part": a.part,
            **vars(plans[a.part]),
            "arms": {n: asdict(arms_[n]) for n in arms},
            "topology": "the seed" if a.topology is None else a.topology,
        },
        "metrics": flat(summary),
        "raw": [f"{where}/raw.jsonl.gz"],
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (a.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities)
