"""Experiment 0: does the firing of today's field carry direction and rhythm at all?

A newborn field with learning stopped is touched in pairs of ways that end in exactly the same
touch and differ only in what came before: a stroke to the right or to the left, or taps with the
same intervals in another order. The firing of the 112 inner units in a window around that last
touch is read by an outside linear readout. Plan and lines: notes/exp0_plan_20270101.md.

    python research/outer-worlds/code/pilot.py --out research/outer-worlds/results/exp0 \
        --seeds 17000 17016
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import multiprocessing as mp
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from field import Field, Rule, _d, _i, net  # noqa: E402

THEME = "outer-worlds"
SETTLE_MS, WARM_MS = 3000, 500
PLACES = tuple(range(3, 13))
CURRENT, STEP_MS = 1.2, 6
WINDOW_MS = 40
DELAYS = (0, 50, 100, 200)
REPS = 100
REST_MS = (400, 500)
PICK, RIDGE = 20, 10.0
FOLDS = 5
INTERVALS = {"fast": (10, 30), "slow": (30, 90)}
TASKS = ("direction", "rhythm_last_fast", "rhythm_last_slow",
         "rhythm_order_fast", "rhythm_order_slow")  # fmt: skip
SPLITS = ("trained", "near", "far", "shuffled")
LINE, LINE_LOW, NOT_CARRIED = 0.75, 0.65, 0.60
LIFE = Rule(wire=False, threshold=True)
FROZEN = Rule(wire=False, threshold=False)

Touch = tuple[int, int, float]  # ms from the start, receptor, current


def pattern(task: str, group: int, place: int) -> list[Touch]:
    """The touches of one trial. Both groups of a task end in the same touch at the same ms."""
    if task == "direction":
        side = -1 if group == 0 else 1  # group 0 comes from the left and moves right
        return [(i * STEP_MS, place + side * (3 - i), CURRENT) for i in range(4)]
    kind, speed = task.rsplit("_", 1)
    short, long = INTERVALS[speed]
    first = short if group == 0 else long
    if kind == "rhythm_last":  # short-long or long-short
        times = [0, first, short + long]
    elif kind == "rhythm_order":  # short-long-long or long-short-long
        times = [0, first, short + long, short + 2 * long]
    else:
        raise ValueError(task)
    return [(t, r, CURRENT) for t in times for r in (place - 1, place, place + 1)]


def schedule(seed: int, reps: int) -> tuple[np.ndarray, np.ndarray]:
    """Rows of (task, group, place) in the order drawn by lot, and the rest after each."""
    rows = [(t, g, p) for t in range(len(TASKS)) for g in (0, 1) for p in PLACES] * reps
    rng = np.random.default_rng([seed, 7])
    order = rng.permutation(len(rows))
    rests = rng.integers(REST_MS[0], REST_MS[1] + 1, len(rows))
    return np.array(rows, dtype=np.int16)[order], rests


def tail_ms() -> int:
    return DELAYS[-1] + WINDOW_MS


def kept(paths: list[str]) -> list[str]:
    """Where the raw files are, from the top of the repository when they are inside it."""
    top = Path(__file__).resolve().parents[3]
    out = []
    for p in paths:
        full = Path(p).resolve()
        out.append(full.relative_to(top).as_posix() if full.is_relative_to(top) else str(full))
    return out


def one_field(job: tuple[int, int, str]) -> str:
    """All trials of one wiring. Writes spikes per trial, window and unit."""
    seed, reps, out = job
    w = net(seed)
    life = Field(w, seed, SETTLE_MS, LIFE)
    life.run(SETTLE_MS)
    born = life.state()
    rows, rests = schedule(seed, reps)
    last = [max(t for t, _, _ in pattern(TASKS[t], g, p)) for t, g, p in rows]
    total = WARM_MS + int(sum(last) - len(rows) + len(rows) * tail_ms() + rests.sum())
    lab = Field(w, seed + 500_000, total, FROZEN)
    lab.load(born)
    lab.run(WARM_MS)
    counts = np.zeros((len(rows), len(DELAYS), w.n), dtype=np.uint8)
    for k, (t, g, p) in enumerate(rows):
        touches = pattern(TASKS[t], int(g), int(p))
        off = [float(ms) for ms, _, _ in touches]
        units = [w.receptors[r] for _, r, _ in touches]
        lab.lib.sim_inject(lab.ptr, len(touches), _d(off), _i(units),
                           _d([c for _, _, c in touches]))  # fmt: skip
        lab.run(last[k] - 1)  # the last touch falls 1 ms into the first window
        at = 0
        for d, delay in enumerate(DELAYS):
            if delay > at:
                lab.run(delay - at)
            counts[k, d] = np.minimum(lab.run(WINDOW_MS), 255)
            at = delay + WINDOW_MS
        lab.run(int(rests[k]))
    path = Path(out) / "raw" / f"seed_{seed}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, counts=counts, rows=rows, rests=rests, base=born.base,
                        receptors=np.array(w.receptors))  # fmt: skip
    return str(path)


def readout(x_fit: np.ndarray, y_fit: np.ndarray, x_new: np.ndarray, y_new: np.ndarray) -> float:
    """Share right of a readout made on ``fit``: the PICK units whose firing differs most between
    the two groups there, then a ridge on them. A score of exactly 0 counts as half."""
    a, b = x_fit[y_fit == 0], x_fit[y_fit == 1]
    spread = np.sqrt((a.var(0) + b.var(0)) / 2)
    spread[spread == 0] = np.inf
    top = np.argsort(-np.abs(b.mean(0) - a.mean(0)) / spread, kind="stable")[:PICK]
    x_fit, x_new = x_fit[:, top], x_new[:, top]
    mu, sd = x_fit.mean(0), x_fit.std(0)
    sd[sd == 0] = 1.0
    z = (x_fit - mu) / sd
    target = np.where(y_fit == 1, 1.0, -1.0)
    weights = np.linalg.solve(z.T @ z + RIDGE * np.eye(z.shape[1]), z.T @ (target - target.mean()))
    score = (x_new - mu) / sd @ weights + target.mean()
    right = np.where(score == 0, 0.5, (score > 0) == (y_new == 1))
    return float(right.mean())


def folds(y: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Which of the FOLDS parts each trial is in; the two groups are spread evenly."""
    part = np.zeros(len(y), dtype=int)
    for g in (0, 1):
        idx = rng.permutation(np.nonzero(y == g)[0])
        part[idx] = np.arange(len(idx)) % FOLDS
    return part


def within(x: np.ndarray, y: np.ndarray, place: np.ndarray, rng: np.random.Generator,
           shuffle: bool = False, places: tuple[int, ...] | None = None) -> float:  # fmt: skip
    got = []
    for p in PLACES if places is None else places:
        here = place == p
        xs, ys = x[here], y[here].copy()
        if shuffle:
            ys = rng.permutation(ys)
        part = folds(ys, rng)
        got.append(np.mean([readout(xs[part != f], ys[part != f], xs[part == f], ys[part == f])
                            for f in range(FOLDS)]))  # fmt: skip
    return float(np.mean(got))


def across(x: np.ndarray, y: np.ndarray, place: np.ndarray, held: list[tuple[int, ...]]) -> float:
    got = []
    for out in held:
        new = np.isin(place, out)
        got.append(readout(x[~new], y[~new], x[new], y[new]))
    return float(np.mean(got))


def measure(path: str) -> dict[str, float]:
    """Every value of one wiring, from its raw file alone."""
    raw = np.load(path)
    counts, rows = raw["counts"].astype(float), raw["rows"]
    receptors = raw["receptors"]
    inner = np.setdiff1d(np.arange(counts.shape[2]), receptors)
    seed = int(Path(path).stem.split("_")[1])
    half = len(PLACES) // 2
    near = [(p,) for p in PLACES]
    far = [PLACES[:half], PLACES[half:]]
    out: dict[str, float] = {}
    for t, task in enumerate(TASKS):
        of = rows[:, 0] == t
        y, place = rows[of, 1], rows[of, 2]
        for d, delay in enumerate(DELAYS):
            rng = np.random.default_rng([seed, 11, t, d])
            x = counts[of][:, d][:, inner]
            tag = f"{task}__d{delay}"
            out[f"trained__{tag}"] = within(x, y, place, rng)
            out[f"near__{tag}"] = across(x, y, place, near)
            out[f"far__{tag}"] = across(x, y, place, far)
            out[f"shuffled__{tag}"] = within(x, y, place, rng, shuffle=True)
            out[f"receptors__{tag}"] = within(counts[of][:, d][:, receptors], y, place, rng)
            out[f"spikes__{tag}"] = float(x.sum(1).mean())
    return out


def interval(values: np.ndarray, seed: int = 0, draws: int = 10_000) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), (draws, len(values)))].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(values.mean()), float(lo), float(hi)


def judge(per_seed: dict[str, dict[str, float]]) -> dict[str, Any]:
    keys = sorted(next(iter(per_seed.values())))
    table = {k: interval(np.array([v[k] for v in per_seed.values()])) for k in keys}

    def carried(task: str, split: str = "trained") -> bool:
        mean, lo, _ = table[f"{split}__{task}__d0"]
        return mean >= LINE and lo > LINE_LOW

    def word(task: str) -> str:
        mean = table[f"trained__{task}__d0"][0]
        return "carried" if carried(task) else "not carried" if mean <= NOT_CARRIED else "weak"

    def longest(task: str) -> int:
        ok = [d for d in DELAYS if table[f"trained__{task}__d{d}"][0] >= LINE]
        return max(ok) if ok else -1

    lines = {
        "L0_the_measure_is_sound": all(0.45 <= table[f"shuffled__{t}__d0"][0] <= 0.55
                                       for t in TASKS),  # fmt: skip
        "L1_direction_is_carried": carried("direction"),
        "L2_the_last_interval_is_carried": carried("rhythm_last_fast")
        or carried("rhythm_last_slow"),
        "L3_the_order_of_intervals_is_carried": carried("rhythm_order_fast")
        or carried("rhythm_order_slow"),
        "L4_read_at_places_never_shown": any(carried(t, "far") for t in TASKS),
    }
    return {
        "lines": lines,
        "judged": lines["L0_the_measure_is_sound"],
        "word": {t: word(t) for t in TASKS},
        "longest_delay_ms_at_0.75": {t: longest(t) for t in TASKS},
        "mean_low_high": {k: [round(x, 4) for x in v] for k, v in table.items()},
    }


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, check=True,
                              capture_output=True, text=True).stdout.strip()  # fmt: skip
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17000, 17016), metavar=("FROM", "TO"))
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(one_field, [(s, args.reps, str(out)) for s in seeds], chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per_seed = {str(s): v for s, v in zip(seeds, values, strict=True)}
    judged = judge(per_seed)
    (out / "summary.json").write_text(json.dumps(per_seed, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    command = (f"python research/{THEME}/code/pilot.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]} --reps {args.reps}")  # fmt: skip
    result = {
        "schema": "sparkbrain-result/1",
        "theme": THEME,
        "task": "exp0_carried_at_birth",
        "agent": "claude-duet",
        "command": command,
        "commit": commit(),
        "seeds": seeds,
        "config": {"places": PLACES, "window_ms": WINDOW_MS, "delays_ms": DELAYS,
                   "reps": args.reps, "pick": PICK, "ridge": RIDGE, "folds": FOLDS,
                   "intervals_ms": INTERVALS, "step_ms": STEP_MS, "current": CURRENT,
                   "rest_ms": REST_MS},  # fmt: skip
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": kept(paths),
        "created": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat("T", "seconds"),
    }
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({k: judged[k] for k in ("lines", "word", "longest_delay_ms_at_0.75")},
                     indent=1))  # fmt: skip


if __name__ == "__main__":
    main()
