"""Experiment 1: the same newborn fields raised in worlds that differ only in stroke direction.

Five worlds touch the same receptors at the same times; only the order within a stroke differs
(R: 90% rightward, L: 10% rightward, B: half and half, S: order drawn by lot, N: no strokes).
After 240 s the wiring and thresholds are frozen and the direction trials of pilot.py are given:
a first half with nothing silenced, where a rightward group, a leftward group and a matched
control group are chosen, and a second half run four times on the same noise (nothing silenced,
each of the three groups silenced). Plan and lines: notes/exp1_plan_20270101.md.

    python research/outer-worlds/code/rear.py --out research/outer-worlds/results/exp1 \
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
from field import Field, Rule, _d, _i, net  # noqa: E402

from sparkbrain.runtime import FieldPhysics, LiveField  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("R", "L", "B", "S", "N")
SHARE_RIGHT = {"R": 0.9, "L": 0.1, "B": 0.5}
SETTLE_MS, REAR_MS, WARM_MS = 3000, 240_000, 500
GAP_MS = (200, 300)
REPS = 50  # per direction and place, in each half
GROUP = 8
PREFERS = 0.3
LABS = ("whole", "no_right", "no_left", "no_control")
LIFE = Rule(wire=True, threshold=True)
LAST_MS = 3 * pilot.STEP_MS


def strokes(seed: int, world: str, rear_ms: int = REAR_MS) -> list[tuple[int, list[int]]]:
    """When each stroke starts and the order its four receptors are touched in. The times, the
    receptors and the draws are the same in every world; only the order differs."""
    rng = np.random.default_rng([seed, 21])
    out, t = [], 0
    while t + GAP_MS[1] <= rear_ms:
        start, u, lot = int(rng.integers(0, 13)), float(rng.random()), rng.permutation(4)
        four = [start + i for i in range(4)]
        if world == "S":
            order = [four[i] for i in lot]
        elif world != "N":
            order = four if u < SHARE_RIGHT[world] else four[::-1]
        if world != "N":
            out.append((t, order))
        t += int(rng.integers(GAP_MS[0], GAP_MS[1] + 1))
    return out


def trials(seed: int, half: int, reps: int) -> tuple[np.ndarray, np.ndarray]:
    """Rows of (direction, place) in the order drawn by lot (0: rightward), and the rests."""
    rows = [(g, p) for g in (0, 1) for p in pilot.PLACES] * reps
    rng = np.random.default_rng([seed, 31 + half])
    order = rng.permutation(len(rows))
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(rows))
    return np.array(rows, dtype=np.int16)[order], rests


def preference(counts: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Per unit: (rightward - leftward), averaged over the places, in units of the spread
    within one direction at one place. Positive: fires more after a rightward stroke."""
    diff, var = [], []
    for p in pilot.PLACES:
        a = counts[(rows[:, 0] == 0) & (rows[:, 1] == p)]
        b = counts[(rows[:, 0] == 1) & (rows[:, 1] == p)]
        diff.append(a.mean(0) - b.mean(0))
        var.append((a.var(0) + b.var(0)) / 2)
    return np.mean(diff, 0) / np.sqrt(np.mean(var, 0) + 1e-6)


def groups(pref: np.ndarray, mean: np.ndarray, inner: np.ndarray,
           pool: np.ndarray) -> dict[str, np.ndarray]:  # fmt: skip
    """Among ``pool`` (the excitatory inner units): the GROUP that prefer rightward most, the
    GROUP that prefer leftward most and a control unit for each of them (the unused one whose
    mean firing is closest). The rest: every other inner unit."""
    by = pool[np.argsort(-pref[pool], kind="stable")]
    right, left = by[:GROUP], by[-GROUP:][::-1]
    free = [int(u) for u in by[GROUP:-GROUP]]
    control = []
    for u in [*right, *left]:
        twin = min(free, key=lambda v: (abs(mean[v] - mean[u]), v))
        free.remove(twin)
        control.append(twin)
    rest = np.setdiff1d(inner, [*right, *left, *control])
    return {"right": right, "left": left, "control": np.array(control), "rest": rest}


def give(lab: Field, w: Any, direction: int, place: int) -> np.ndarray:
    touches = pilot.pattern("direction", direction, place)
    lab.lib.sim_inject(lab.ptr, len(touches), _d([float(ms) for ms, _, _ in touches]),
                       _i([w.receptors[r] for _, r, _ in touches]),
                       _d([c for _, _, c in touches]))  # fmt: skip
    lab.run(LAST_MS - 1)  # the last touch falls 1 ms into the window
    return np.minimum(lab.run(pilot.WINDOW_MS), 255)


def one_field(job: tuple[int, str, int, int, str]) -> str:
    seed, world, reps, rear_ms, out = job
    w = net(seed)
    life = Field(w, seed, SETTLE_MS + rear_ms, LIFE)
    life.run(SETTLE_MS)
    at = 0
    for t, order in strokes(seed, world, rear_ms):
        life.run(t - at)
        at = t
        life.lib.sim_inject(life.ptr, 4, _d([i * float(pilot.STEP_MS) for i in range(4)]),
                            _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
    life.run(rear_ms - at)
    grown = life.state()
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    per = LAST_MS - 1 + pilot.WINDOW_MS

    def lab(half: int, rests: np.ndarray, mute: Any = ()) -> Field:
        f = Field(w, seed + 500_000 + 100_000 * half, WARM_MS + len(rests) * per + int(rests.sum()),
                  pilot.FROZEN)  # fmt: skip
        f.load(grown)
        f.mute(mute)
        f.run(WARM_MS)
        return f

    rows_a, rests_a = trials(seed, 0, reps)
    first = lab(0, rests_a)
    half_a = np.zeros((len(rows_a), w.n), dtype=np.uint8)
    for k, (g, p) in enumerate(rows_a):
        half_a[k] = give(first, w, int(g), int(p))
        first.run(int(rests_a[k]))
    sets = groups(preference(half_a.astype(float), rows_a), half_a.mean(0), inner,
                  inner[w.excit[inner]])
    rows_b, rests_b = trials(seed, 1, reps)
    silenced = ((), sets["right"], sets["left"], sets["control"])
    labs = [lab(1, rests_b, mute) for mute in silenced]
    half_b = np.zeros((len(LABS), len(rows_b), w.n), dtype=np.uint8)
    for k, (g, p) in enumerate(rows_b):
        for i, f in enumerate(labs):
            half_b[i, k] = give(f, w, int(g), int(p))
            f.run(int(rests_b[k]))
    units = LiveField(FieldPhysics(exc_gain=3.0), noise_seed=0, topology_seed=seed).field.units
    path = Path(out) / "raw" / f"seed_{seed}_{world}.npz"
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path, half_a=half_a, rows_a=rows_a, half_b=half_b, rows_b=rows_b, inner=inner,
        receptors=np.array(w.receptors), w=grown.w.astype(np.float32), base=grown.base,
        xy=np.array([(units[u].x, units[u].y) for u in range(w.n)]),
        **{f"set_{k}": v for k, v in sets.items()},
    )  # fmt: skip
    return str(path)


def silenced_drop(half_b: np.ndarray, rows_b: np.ndarray, rest: np.ndarray) -> dict[str, float]:
    """How much the rest of the field answers less, per silenced group and direction, as a share
    of its answer with nothing silenced (same trials, same noise)."""
    answer = half_b[:, :, rest].astype(float).sum(2)
    out = {}
    for i, name in enumerate(LABS[1:], start=1):
        for g, way in enumerate(("right", "left")):
            of = rows_b[:, 0] == g
            out[f"{name}__{way}"] = float((answer[0, of] - answer[i, of]).mean()
                                          / answer[0, of].mean())  # fmt: skip
    return out


def measure(path: str) -> dict[str, float]:
    raw = np.load(path)
    seed = int(Path(path).stem.split("_")[1])
    world = Path(path).stem.split("_")[2]
    inner, rows_a, rows_b = raw["inner"], raw["rows_a"], raw["rows_b"]
    half_a, half_b = raw["half_a"].astype(float), raw["half_b"]
    whole_b = half_b[0].astype(float)
    counts, rows = np.concatenate([half_a, whole_b]), np.concatenate([rows_a, rows_b])
    x, y, place = counts[:, inner], rows[:, 0], rows[:, 1]
    rng = np.random.default_rng([seed, 41, WORLDS.index(world)])
    half = len(pilot.PLACES) // 2
    out = {
        "trained": pilot.within(x, y, place, rng),
        "far": pilot.across(x, y, place, [pilot.PLACES[:half], pilot.PLACES[half:]]),
        "shuffled": pilot.within(x, y, place, rng, shuffle=True),
        "spikes": float(x.sum(1).mean()),
    }
    pref = preference(counts, rows)[inner]
    pa, pb = preference(half_a, rows_a)[inner], preference(whole_b, rows_b)[inner]
    n_right = int(((pa >= PREFERS) & (pb >= PREFERS)).sum())
    n_left = int(((pa <= -PREFERS) & (pb <= -PREFERS)).sum())
    out |= {"lean": float(pref.mean()), "prefer_right": n_right, "prefer_left": n_left,
            "prefer_both": min(n_right, n_left), "prefer_any": n_right + n_left,
            "same_in_both_halves": float(np.corrcoef(pa, pb)[0, 1])}  # fmt: skip
    drop = silenced_drop(half_b, rows_b, raw["set_rest"])
    own = (drop["no_right__right"] + drop["no_left__left"]) / 2
    other = (drop["no_right__left"] + drop["no_left__right"]) / 2
    out |= {f"drop__{k}": v for k, v in drop.items()}
    out |= {"drop_own": own, "drop_other": other, "drop_own_minus_other": own - other,
            "drop_control": (drop["no_control__right"] + drop["no_control__left"]) / 2}
    xy = raw["xy"]
    r, left = xy[raw["set_right"]], xy[raw["set_left"]]

    def far_apart(a: np.ndarray, b: np.ndarray) -> float:
        d = np.sqrt(((a[:, None] - b[None]) ** 2).sum(2))
        return float(d[d > 0].mean()) if a is b else float(d.mean())

    out["apart_minus_together"] = far_apart(r, left) - (far_apart(r, r) + far_apart(left, left)) / 2
    return out


def judge(per: dict[str, dict[str, dict[str, float]]]) -> dict[str, Any]:
    """``per[world][seed][metric]``. Lines M0-M4 of the plan."""
    seeds = sorted(per["B"])

    def col(world: str, key: str) -> np.ndarray:
        return np.array([per[world][s][key] for s in seeds], dtype=float)

    table = {f"{k}__{wd}": [round(v, 4) for v in pilot.interval(col(wd, k))]
             for wd in WORLDS for k in sorted(per["B"][seeds[0]])}  # fmt: skip
    pairs = {
        "lean__R_minus_L": col("R", "lean") - col("L", "lean"),
        "far__B_minus_N": col("B", "far") - col("N", "far"),
        "prefer_both__B_minus_S": col("B", "prefer_both") - col("S", "prefer_both"),
        "prefer_both__B_minus_N": col("B", "prefer_both") - col("N", "prefer_both"),
        "drop_own_minus_other__B_minus_N": col("B", "drop_own_minus_other")
        - col("N", "drop_own_minus_other"),
        "drop_own_minus_other__B_minus_S": col("B", "drop_own_minus_other")
        - col("S", "drop_own_minus_other"),
    }
    table |= {k: [round(v, 4) for v in pilot.interval(v_)] for k, v_ in pairs.items()}
    lean, far, both = table["lean__R_minus_L"], table["far__B_minus_N"], \
        table["prefer_both__B_minus_S"]  # fmt: skip
    d = table["drop_own_minus_other__B"]
    own, other = table["drop_own__B"][0], table["drop_other__B"][0]
    lines = {
        "M0_the_measure_is_sound": all(0.45 <= table[f"shuffled__{wd}"][0] <= 0.55
                                       for wd in WORLDS),  # fmt: skip
        "M1_the_world_leaves_a_mark": lean[1] > 0 or lean[2] < 0,
        "M2_direction_is_read_across_places": table["far__B"][0] >= 0.60 and far[1] > 0,
        "M3_two_preferences_grow_in_one_field": both[1] > 0,
        "M4_silencing_a_group_costs_its_own_direction": d[1] > 0 and own >= 2 * other,
    }
    return {"lines": lines, "judged": lines["M0_the_measure_is_sound"], "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17100, 17116), metavar=("FROM", "TO"))
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--rear-ms", type=int, default=REAR_MS)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(range(*args.seeds))
    jobs = [(s, wd, args.reps, args.rear_ms, str(out)) for s in seeds for wd in WORLDS]
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per: dict[str, dict[str, dict[str, float]]] = {wd: {} for wd in WORLDS}
    for (s, wd, *_), v in zip(jobs, values, strict=True):
        per[wd][str(s)] = v
    judged = judge(per)
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/rear.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.reps != REPS or args.rear_ms != REAR_MS:
        command += f" --reps {args.reps} --rear-ms {args.rear_ms}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp1_raised_by_direction",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "share_right": SHARE_RIGHT, "rear_ms": args.rear_ms,
                   "gap_ms": GAP_MS, "reps_per_half": args.reps, "group": GROUP,
                   "prefers": PREFERS, "window_ms": pilot.WINDOW_MS, "places": pilot.PLACES},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
