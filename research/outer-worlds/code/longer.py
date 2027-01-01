"""Experiment 5: does a division of work grow when the field lives longer?

Experiment 4 raised fields for 240 s under the rule that can write direction (``first30``) and
found the world's direction in the cells' preferences, but no group whose silencing costs only
its own direction and no left/right division in the two-sided world. Here the same six worlds
are lived for 240 s, 960 s and 3840 s on fresh wirings (the same wirings at every age), and each
grown field is measured exactly as in experiment 4 (``groups.one_field`` and ``groups.measure``,
unchanged). Each age is a life of its own from the same start. Plan and lines:
notes/exp5_plan_20270101.md.

    python research/outer-worlds/code/longer.py --out research/outer-worlds/results/exp5 \
        --seeds 17400 17432
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import groups  # noqa: E402
import pilot  # noqa: E402
import side_links  # noqa: E402

THEME = "outer-worlds"
RULE = "first30"
AGES_S = (240, 960, 3840)
WORLDS = groups.WORLDS
# (metric, world, world it is compared with): the differences whose growth with age is judged
GROWTH = {
    "T1_the_mark_grows": ("lean", "R", "L"),
    "T2_the_sides_grow_apart": ("lean_left_minus_right_side", "H", "S"),
    "T3_silencing_grows_more_specific_B": ("drop_own_minus_other", "B", "S"),
    "T4_silencing_grows_more_specific_H": ("drop_own_minus_other", "H", "S"),
}
WATCHED = (("prefer_both", "B", "S"), ("links_right_minus_left", "R", "L"),
           ("side_links", "H", "S"), ("side_links", "H", "B"))  # fmt: skip


def age_dir(out: Path, age_s: int) -> Path:
    return out / f"age{age_s}"


def measure(path: str) -> dict[str, float]:
    """Experiment 4's measures, and the side check that was added after its run."""
    _, seed, _ = groups.tag(path)
    return groups.measure(path) | {"side_links": side_links.side_lean(Path(path), seed)}


def judge(per: dict[str, dict[str, dict[str, dict[str, float]]]]) -> dict[str, Any]:
    """``per[age][world][seed][metric]``. Per age: experiment 4's lines P0-P5, by its own code.
    Across ages: does the oldest exceed the youngest, wiring by wiring (T1-T4)?"""
    ages = sorted(per, key=lambda a: int(a[3:]))
    seeds = sorted(per[ages[0]]["B"])
    lines: dict[str, Any] = {}
    table: dict[str, list[float]] = {}
    for a in ages:
        one = groups.judge({RULE: per[a]})
        lines[a] = one["lines"][RULE]
        table |= {f"{a}__{k}": v for k, v in one["mean_low_high"].items()}

    def gap(age: str, key: str, wa: str, wb: str) -> np.ndarray:
        return np.array([per[age][wa][s][key] - per[age][wb][s][key] for s in seeds], dtype=float)

    def cell(values: np.ndarray) -> list[float]:
        return [round(v, 4) for v in pilot.interval(values)]

    for key, wa, wb in WATCHED:
        for a in ages:
            table[f"{a}__{key}__{RULE}__{wa}_minus_{wb}"] = cell(gap(a, key, wa, wb))
    young, old = ages[0], ages[-1]
    grow = {}
    for name, (key, wa, wb) in GROWTH.items():
        for a in ages[1:]:
            more = cell(gap(a, key, wa, wb) - gap(young, key, wa, wb))
            table[f"grow__{key}__{RULE}__{wa}_minus_{wb}__{a}_minus_{young}"] = more
        grow[name] = bool(
            table[f"grow__{key}__{RULE}__{wa}_minus_{wb}__{old}_minus_{young}"][1] > 0)
    for key, wa, wb in WATCHED:
        for a in ages[1:]:
            more = cell(gap(a, key, wa, wb) - gap(young, key, wa, wb))
            table[f"grow__{key}__{RULE}__{wa}_minus_{wb}__{a}_minus_{young}"] = more
    lines["growth"] = grow
    sound = all(lines[a]["P0_the_measure_is_sound"] for a in ages)
    return {"lines": lines, "judged": sound, "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17400, 17432), metavar=("FROM", "TO"))
    ap.add_argument("--ages", type=int, nargs="+", default=list(AGES_S))
    ap.add_argument("--reps", type=int, default=groups.REPS)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    # the longest lives first, so that the pool's workers stay evenly loaded to the end
    jobs = [(s, wd, RULE, args.reps, a * 1000, str(age_dir(out, a)))
            for a in sorted(args.ages, reverse=True) for s in seeds for wd in WORLDS]  # fmt: skip
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(groups.one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per: dict[str, dict[str, dict[str, dict[str, float]]]] = {
        f"age{a}": {wd: {} for wd in WORLDS} for a in sorted(args.ages)}  # fmt: skip
    for (s, wd, _, _, ms, _), v in zip(jobs, values, strict=True):
        per[f"age{ms // 1000}"][wd][str(s)] = v
    judged = judge(per)
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/longer.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.ages != list(AGES_S) or args.reps != groups.REPS:
        command += " --ages " + " ".join(map(str, args.ages)) + f" --reps {args.reps}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp5_longer_life",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "rule": RULE, "ages_s": sorted(args.ages),
                   "h_share": groups.H_SHARE, "left_cols": groups.LEFT_COLS,
                   "right_cols": groups.RIGHT_COLS, "step_ms": groups.STEP_MS,
                   "event_ms": groups.EVENT_MS, "reps_per_half": args.reps,
                   "starts": groups.STARTS, "side_cols": side_links.SIDES},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
