"""Experiment 2: is the world's direction written into the field when the strokes are slower
than the 20 ms the wiring rule looks back?

Worlds R, L, S and N as in rear.py, with the four touches of a stroke 25 or 60 ms apart (new
fields) or 6 ms apart (the fields saved by rear.py, loaded). After freezing: the strength of
rightward against leftward links, and how far to the right the firing spreads after one touch.
Plan and lines: notes/exp2_plan_20270101.md.

    python research/outer-worlds/code/slow.py --out research/outer-worlds/results/exp2 \
        --seeds 17100 17116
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

import pilot  # noqa: E402
import rear  # noqa: E402
from field import Field, _d, _i, net  # noqa: E402

from sparkbrain.runtime import FieldPhysics, LiveField  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("R", "L", "S", "N")
STEPS = (6, 25, 60)
SAVED_STEP = 6  # raised by rear.py
STROKES = 960
PAUSE_MS = (182, 282)  # from the last touch of a stroke to the first of the next, as in rear.py
TOUCHED = tuple(range(3, 13))
SIDE = 3  # columns counted on each side of a touch
TOUCH_REPS, ORDER_REPS = 40, 30
STARTS = tuple(range(13))


def strokes(seed: int, world: str, step: int, n: int = STROKES) -> tuple[list, int]:
    """Start time and touch order of each stroke, and how long the life is. Places, draws and
    times are the same in every world; only the order within a stroke differs."""
    rng = np.random.default_rng([seed, 21])
    out, t = [], 0
    for _ in range(n):
        start, u, lot = int(rng.integers(0, 13)), float(rng.random()), rng.permutation(4)
        four = [start + i for i in range(4)]
        if world == "S":
            out.append((t, [four[i] for i in lot]))
        elif world != "N":
            out.append((t, four if u < rear.SHARE_RIGHT[world] else four[::-1]))
        t += 3 * step + int(rng.integers(PAUSE_MS[0], PAUSE_MS[1] + 1))
    return out, t


def touch(lab: Field, w: Any, order: list[int], step: int) -> None:
    lab.lib.sim_inject(lab.ptr, len(order), _d([i * float(step) for i in range(len(order))]),
                       _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * len(order)))


def raise_field(seed: int, world: str, step: int, n: int) -> Any:
    w = net(seed)
    made, life_ms = strokes(seed, world, step, n)
    life = Field(w, seed, rear.SETTLE_MS + life_ms, rear.LIFE)
    life.run(rear.SETTLE_MS)
    at = 0
    for t, order in made:
        life.run(t - at)
        at = t
        touch(life, w, order, step)
    life.run(life_ms - at)
    return life.state()


def one_field(job: tuple[int, str, int, int, str, str]) -> str:
    seed, world, step, n, saved, out = job
    w = net(seed)
    touches = np.array([m for m in TOUCHED] * TOUCH_REPS, dtype=np.int16)
    orders = np.array([(g, s) for g in (0, 1) for s in STARTS] * ORDER_REPS, dtype=np.int16)
    rng = np.random.default_rng([seed, 61])
    touches, orders = touches[rng.permutation(len(touches))], orders[rng.permutation(len(orders))]
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(touches) + len(orders))
    total = (rear.WARM_MS + int(rests.sum()) + len(touches) * pilot.WINDOW_MS
             + len(orders) * (3 * step - 1 + pilot.WINDOW_MS))  # fmt: skip
    lab = Field(w, seed + 800_000, total, pilot.FROZEN)
    if step == SAVED_STEP:
        raw = np.load(Path(saved) / f"seed_{seed}_{world}.npz")
        grown = lab.state()
        grown.w[:], grown.base[:] = raw["w"], raw["base"]
    else:
        grown = raise_field(seed, world, step, n)
    lab.load(grown)
    lab.run(rear.WARM_MS)
    after_touch = np.zeros((len(touches), w.n), dtype=np.uint8)
    for k, m in enumerate(touches):
        touch(lab, w, [int(m)], step)
        after_touch[k] = np.minimum(lab.run(pilot.WINDOW_MS), 255)
        lab.run(int(rests[k]))
    after_stroke = np.zeros((len(orders), w.n), dtype=np.uint8)
    for k, (g, s) in enumerate(orders):
        four = [int(s) + i for i in range(4)]
        touch(lab, w, four if g == 0 else four[::-1], step)
        lab.run(3 * step - 1)
        after_stroke[k] = np.minimum(lab.run(pilot.WINDOW_MS), 255)
        lab.run(int(rests[len(touches) + k]))
    path = Path(out) / "raw" / f"step{step}_seed{seed}_{world}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, after_touch=after_touch, touches=touches, after_stroke=after_stroke,
                        orders=orders, w=np.asarray(grown.w, dtype=np.float64), base=grown.base)
    return str(path)


def link_lean(now: np.ndarray, born: np.ndarray, step_x: np.ndarray) -> dict[str, float]:
    """Mean strength (as a share of the strength at birth) of the excitatory links that point
    rightward and of those that point leftward."""
    on = born > 0
    gain = now[on] / born[on]
    right, left = float(gain[step_x[on] > 0].mean()), float(gain[step_x[on] < 0].mean())
    return {"links_right": right, "links_left": left, "links_right_minus_left": right - left}


def spread(after_touch: np.ndarray, touches: np.ndarray, x: np.ndarray, inner: np.ndarray) -> float:
    """After one touch at column m: firing per unit in the SIDE columns right of m against the
    SIDE columns left of it, (right - left) / (right + left), averaged over the touched places."""
    got = []
    for m in sorted(set(touches.tolist())):
        fired = after_touch[touches == m].astype(float).mean(0)
        right = fired[inner[(x[inner] > m) & (x[inner] <= m + SIDE)]].mean()
        left = fired[inner[(x[inner] < m) & (x[inner] >= m - SIDE)]].mean()
        got.append((right - left) / (right + left) if right + left > 0 else 0.0)
    return float(np.mean(got))


def measure(path: str) -> dict[str, float]:
    name = Path(path).stem.split("_")
    seed = int(name[1][4:])
    raw, w = np.load(path), net(seed)
    x = columns(seed)
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    step_x = x[np.asarray(w.dst)] - x[np.asarray(w.src)]
    out = link_lean(raw["w"], np.asarray(w.w, dtype=float), step_x)
    out["spread_right"] = spread(raw["after_touch"], raw["touches"], x, inner)
    counts, rows = raw["after_stroke"].astype(float)[:, inner], raw["orders"]
    y, place = rows[:, 0], rows[:, 1]
    diff, var = [], []
    for s in STARTS:
        a, b = counts[(y == 0) & (place == s)], counts[(y == 1) & (place == s)]
        diff.append(a.mean(0) - b.mean(0))
        var.append((a.var(0) + b.var(0)) / 2)
    out["order_lean"] = float((np.mean(diff, 0) / np.sqrt(np.mean(var, 0) + 1e-6)).mean())
    rng = np.random.default_rng([seed, 62])
    out["order_read"] = pilot.within(counts, y, place, rng, places=STARTS)
    out["spikes_after_touch"] = float(raw["after_touch"][:, inner].sum(1).mean())
    return out


def columns(seed: int) -> np.ndarray:
    """The grid column of every unit."""
    units = LiveField(FieldPhysics(exc_gain=3.0), noise_seed=0, topology_seed=seed).field.units
    return np.array([units[u].x for u in range(len(units))], dtype=float)


def judge(per: dict[str, dict[str, dict[str, dict[str, float]]]]) -> dict[str, Any]:
    """``per[step][world][seed][metric]``. Lines K0-K2 of the plan, for each step."""
    lines: dict[str, Any] = {}
    table: dict[str, list[float]] = {}
    for step, worlds in per.items():
        seeds = sorted(worlds["N"])

        def col(world: str, key: str, worlds: Any = worlds, seeds: Any = seeds) -> np.ndarray:
            return np.array([worlds[world][s][key] for s in seeds], dtype=float)

        for key in sorted(worlds["N"][seeds[0]]):
            for wd in WORLDS:
                table[f"{key}__step{step}__{wd}"] = [round(v, 4)
                                                     for v in pilot.interval(col(wd, key))]
            for a, b in (("R", "L"), ("R", "S"), ("S", "L")):
                low_high = pilot.interval(col(a, key) - col(b, key))
                table[f"{key}__step{step}__{a}_minus_{b}"] = [round(v, 4) for v in low_high]
        sound = table[f"spread_right__step{step}__N"]
        links = table[f"links_right_minus_left__step{step}__R_minus_L"]
        answer = table[f"spread_right__step{step}__R_minus_L"]
        k0 = bool(sound[1] <= 0 <= sound[2])
        lines[f"step{step}"] = {
            "K0_the_measure_is_sound": k0,
            "K1_direction_is_left_in_the_links": bool(links[1] > 0),
            "K2_direction_shows_in_the_answer": bool(answer[1] > 0) if k0 else None,
        }
    return {"lines": lines, "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17100, 17116), metavar=("FROM", "TO"))
    ap.add_argument("--steps", type=int, nargs="+", default=list(STEPS))
    ap.add_argument("--strokes", type=int, default=STROKES)
    ap.add_argument("--saved", default=str(HERE.parent / "results" / "exp1" / "raw"))
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    jobs = [(s, wd, st, args.strokes, args.saved, str(out))
            for st in args.steps for s in seeds for wd in WORLDS]  # fmt: skip
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per: dict[str, dict[str, dict[str, dict[str, float]]]] = {
        str(st): {wd: {} for wd in WORLDS} for st in args.steps
    }
    for (s, wd, st, *_), v in zip(jobs, values, strict=True):
        per[str(st)][wd][str(s)] = v
    judged = judge(per)
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/slow.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if list(args.steps) != list(STEPS) or args.strokes != STROKES:
        command += f" --steps {' '.join(map(str, args.steps))} --strokes {args.strokes}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp2_slower_strokes",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "steps_ms": list(args.steps), "strokes": args.strokes,
                   "pause_ms": PAUSE_MS, "touched": TOUCHED, "side": SIDE,
                   "window_ms": pilot.WINDOW_MS, "saved_step_ms": SAVED_STEP},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(judged["lines"], indent=1))


if __name__ == "__main__":
    main()
