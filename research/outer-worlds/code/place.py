"""Experiment 7: raised in worlds that differ in where they touch, do groups take on places?

Experiments 1-6 raised the same newborn fields in worlds that differ in the direction of their
strokes and found no division of work by direction. Here the worlds differ in the place: the
skin has a left place (receptors 0-7) and a right place (8-15), and every stroke touches four
neighbouring receptors of one place, in an order drawn by lot (so direction plays no part).

    T   half of the strokes on the left place, half on the right
    L8  80% on the left, 20% on the right
    R8  20% on the left, 80% on the right
    M   the receptors of T, touched as often, but dealt out anew: the four receptors of a stroke
        come from anywhere on the skin (a world that touches as much but has no places)
    N   not touched
    0   the field at birth (settled, no life)

The times of the strokes and the noise are the same in every world. The grown fields are frozen
and stroked on the left and on the right place. A first half with nothing silenced chooses the
group that prefers the left place, the group that prefers the right place and a matched control
group; a second half is run four times on the same noise (nothing silenced, each group
silenced). Plan and lines: notes/exp7_plan_20270101.md.

    python research/outer-worlds/code/place.py --out research/outer-worlds/results/exp7 \
        --seeds 17600 17632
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
import rear  # noqa: E402
from field import Field, _d, _i, net  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("T", "L8", "R8", "M", "N", "0")
RULES = ("today", "first30")
SHARE_LEFT = {"T": 0.5, "L8": 0.8, "R8": 0.2, "M": 0.5}
BASE = (0, 8)  # the first receptor of the left and of the right place
SPOTS = tuple(range(5))  # a stroke starts at BASE + spot and touches four receptors
REPS = 30  # per place, spot and direction, in each half
MIDDLE_COLS = (6, 9)  # the columns between the two places
LABS = ("whole", "no_left", "no_right", "no_control")
SHUFFLED_AT_MOST = 1.0


def strokes(seed: int, world: str, rear_ms: int = rear.REAR_MS) -> list[tuple[int, list[int]]]:
    """When each stroke starts and the four receptors it touches, in the order touched. The
    times are those of experiment 1 (the same draws), in every world."""
    if world in ("N", "0"):
        return []
    if world == "M":
        return dealt_anew(seed, strokes(seed, "T", rear_ms))
    rng, where = np.random.default_rng([seed, 21]), np.random.default_rng([seed, 81])
    out, t = [], 0
    while t + rear.GAP_MS[1] <= rear_ms:
        _, _, lot = int(rng.integers(0, 13)), float(rng.random()), rng.permutation(4)
        spot, u = int(where.integers(0, len(SPOTS))), float(where.random())
        first = BASE[0 if u < SHARE_LEFT[world] else 1] + spot
        out.append((t, [first + int(i) for i in lot]))
        t += int(rng.integers(rear.GAP_MS[0], rear.GAP_MS[1] + 1))
    return out


def dealt_anew(seed: int, base: list[tuple[int, list[int]]]) -> list[tuple[int, list[int]]]:
    """The same times and, in all, the same touches of each receptor, but which four receptors
    make a stroke is drawn by lot from the whole pile (no receptor twice in one stroke)."""
    rng = np.random.default_rng([seed, 82])
    four = rng.permutation(np.array([r for _, order in base for r in order])).reshape(-1, 4)

    def twice(row: np.ndarray) -> list[int]:
        return [k for k in range(4) if (row[:k] == row[k]).any()]

    while True:
        bad = [i for i in range(len(four)) if twice(four[i])]
        if not bad:
            break
        for i in bad:
            for a in twice(four[i]):
                j, b = int(rng.integers(0, len(four))), int(rng.integers(0, 4))
                if four[j, b] in four[i] or four[i, a] in four[j]:
                    continue
                four[i, a], four[j, b] = four[j, b], four[i, a]
    return [(t, [int(r) for r in row]) for (t, _), row in zip(base, four, strict=True)]


def trials(seed: int, half: int, reps: int) -> tuple[np.ndarray, np.ndarray]:
    """Rows of (place, spot, direction) in the order drawn by lot (place 0: left), the rests."""
    rows = [(p, s, g) for p in (0, 1) for s in SPOTS for g in (0, 1)] * reps
    rng = np.random.default_rng([seed, 91 + half])
    order = rng.permutation(len(rows))
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(rows))
    return np.array(rows, dtype=np.int16)[order], rests


def preference(counts: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Per unit: (after a stroke on the left place - after one on the right place), in units of
    the spread among the same strokes. Positive: fires more for the left place."""
    left, right = counts[rows[:, 0] == 0], counts[rows[:, 0] == 1]
    var = [counts[(rows[:, 0] == p) & (rows[:, 1] == s) & (rows[:, 2] == g)].var(0)
           for p in (0, 1) for s in SPOTS for g in (0, 1)]  # fmt: skip
    return (left.mean(0) - right.mean(0)) / np.sqrt(np.mean(var, 0) + 1e-6)


def shares(counts: np.ndarray, inner: np.ndarray) -> np.ndarray:
    """Each unit's count as a share of what the inner units fired in that trial, so that a place
    the whole field answers more loudly to does not by itself make every unit prefer it."""
    return counts / (counts[:, inner].sum(1, keepdims=True) + 1.0)


def choose(pref: np.ndarray, mean: np.ndarray, inner: np.ndarray,
           pool: np.ndarray) -> dict[str, np.ndarray]:  # fmt: skip
    """The GROUP that prefer the left place most, the GROUP that prefer the right place most, a
    control unit for each (closest mean firing) and the rest of the inner units."""
    g = rear.groups(pref, mean, inner, pool)
    return {"left": g["right"], "right": g["left"], "control": g["control"], "rest": g["rest"]}


def give(lab: Field, w: Any, place: int, spot: int, direction: int) -> np.ndarray:
    four = [BASE[place] + spot + i for i in range(4)]
    order = four if direction == 0 else four[::-1]
    lab.lib.sim_inject(lab.ptr, 4, _d([i * float(groups.STEP_MS) for i in range(4)]),
                       _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
    return np.minimum(lab.run(groups.EVENT_MS), 255)


def grow(seed: int, world: str, rule: str, rear_ms: int) -> tuple[Any, Any]:
    """Live the world under the rule from birth. World 0: settled only, no life after."""
    return groups.grow(seed, world, rule, 0 if world == "0" else rear_ms, strokes)


def one_field(job: tuple[int, str, str, int, int, str]) -> str:
    seed, world, rule, reps, rear_ms, out = job
    w, grown = grow(seed, world, rule, rear_ms)
    path = Path(out) / "raw" / f"{rule}_seed{seed}_{world}.npz"
    return in_the_lab(w, seed, grown, reps, path)


def in_the_lab(w: Any, seed: int, grown: Any, reps: int, path: Path) -> str:
    """Freeze the grown field, stroke the two places, choose the groups on the first half and
    silence each on the second. Saves the raw counts to ``path``."""
    inner = np.setdiff1d(np.arange(w.n), w.receptors)

    def lab(half: int, rests: np.ndarray, mute: Any = ()) -> Field:
        total = rear.WARM_MS + len(rests) * groups.EVENT_MS + int(rests.sum())
        f = Field(w, seed + 500_000 + 100_000 * half, total, pilot.FROZEN)
        f.load(grown)
        f.mute(mute)
        f.run(rear.WARM_MS)
        return f

    rows_a, rests_a = trials(seed, 0, reps)
    first = lab(0, rests_a)
    half_a = np.zeros((len(rows_a), w.n), dtype=np.uint8)
    for k, (p, s, g) in enumerate(rows_a):
        half_a[k] = give(first, w, int(p), int(s), int(g))
        first.run(int(rests_a[k]))
    sets = choose(preference(half_a.astype(float), rows_a), half_a.mean(0), inner,
                  inner[w.excit[inner]])
    rows_b, rests_b = trials(seed, 1, reps)
    labs = [lab(1, rests_b, mute) for mute in ((), sets["left"], sets["right"], sets["control"])]
    half_b = np.zeros((len(LABS), len(rows_b), w.n), dtype=np.uint8)
    for k, (p, s, g) in enumerate(rows_b):
        for i, f in enumerate(labs):
            half_b[i, k] = give(f, w, int(p), int(s), int(g))
            f.run(int(rests_b[k]))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path, half_a=half_a, rows_a=rows_a, half_b=half_b, rows_b=rows_b, inner=inner,
        receptors=np.array(w.receptors), w=grown.w.astype(np.float32), base=grown.base,
        xy=groups.places(seed, w.n),
        **{f"set_{k}": v for k, v in sets.items()},
    )  # fmt: skip
    return str(path)


def silenced_drop(half_b: np.ndarray, rows_b: np.ndarray, rest: np.ndarray) -> dict[str, float]:
    """How much the rest of the field answers less, per silenced group and stroked place, as a
    share of its answer with nothing silenced (same trials, same noise)."""
    answer = half_b[:, :, rest].astype(float).sum(2)
    out = {}
    for i, name in enumerate(LABS[1:], start=1):
        for p, place in enumerate(("left", "right")):
            of = rows_b[:, 0] == p
            out[f"{name}__{place}"] = float((answer[0, of] - answer[i, of]).mean()
                                            / max(answer[0, of].mean(), 1e-9))  # fmt: skip
    return out


def steady(pa: np.ndarray, pb: np.ndarray) -> tuple[int, int]:
    """How many units prefer the left place, and the right place, in both halves."""
    return (int(((pa >= rear.PREFERS) & (pb >= rear.PREFERS)).sum()),
            int(((pa <= -rear.PREFERS) & (pb <= -rear.PREFERS)).sum()))  # fmt: skip


def tag(path: str) -> tuple[str, int, str]:
    rule, seed, world = Path(path).stem.rsplit("_", 2)
    return rule, int(seed[4:]), world


def measure(path: str) -> dict[str, float]:
    raw = np.load(path)
    rule, seed, world = tag(path)
    inner, rows_a, rows_b = raw["inner"], raw["rows_a"], raw["rows_b"]
    half_a, half_b = raw["half_a"].astype(float), raw["half_b"]
    whole_b = half_b[0].astype(float)
    counts, rows = np.concatenate([half_a, whole_b]), np.concatenate([rows_a, rows_b])
    answer = counts[:, inner].sum(1)
    on_left, on_right = answer[rows[:, 0] == 0].mean(), answer[rows[:, 0] == 1].mean()
    out = {"spikes": float(answer.mean()),
           "answer_left_minus_right": float((on_left - on_right) / max(answer.mean(), 1e-9))}
    cols = raw["xy"][inner, 0]
    middle = (cols >= MIDDLE_COLS[0]) & (cols <= MIDDLE_COLS[1])
    rng = np.random.default_rng([seed, 93, WORLDS.index(world), RULES.index(rule)])
    mixed_a, mixed_b = rows_a.copy(), rows_b.copy()
    mixed_a[:, 0], mixed_b[:, 0] = rng.permutation(rows_a[:, 0]), rng.permutation(rows_b[:, 0])
    out["prefer_any_shuffled"] = float(sum(steady(preference(half_a, mixed_a)[inner],
                                                  preference(whole_b, mixed_b)[inner])))
    for name, make in (("", lambda c: c), ("_share", lambda c: shares(c, inner))):
        pref = preference(make(counts), rows)[inner]
        pa = preference(make(half_a), rows_a)[inner]
        pb = preference(make(whole_b), rows_b)[inner]
        n_left, n_right = steady(pa, pb)
        out |= {f"lean{name}": float(pref.mean()),
                f"lean_middle{name}": float(pref[middle].mean()),
                f"sharpness{name}": float(np.abs(pref).mean()),
                f"prefer_left{name}": n_left, f"prefer_right{name}": n_right,
                f"prefer_both{name}": min(n_left, n_right),
                f"territory{name}": n_left - n_right,
                f"same_in_both_halves{name}": float(np.corrcoef(pa, pb)[0, 1])}  # fmt: skip
    drop = silenced_drop(half_b, rows_b, raw["set_rest"])
    own = (drop["no_left__left"] + drop["no_right__right"]) / 2
    other = (drop["no_left__right"] + drop["no_right__left"]) / 2
    out |= {f"drop__{k}": v for k, v in drop.items()}
    control = (drop["no_control__left"] + drop["no_control__right"]) / 2
    out |= {"drop_own": own, "drop_other": other, "drop_own_minus_other": own - other,
            "drop_control": control, "drop_own_minus_control": own - control}
    xy = raw["xy"]
    out["right_group_minus_left_group_column"] = float(xy[raw["set_right"], 0].mean()
                                                       - xy[raw["set_left"], 0].mean())  # fmt: skip
    w = net(seed)
    heard = np.isin(w.src, raw["receptors"]) & np.isin(w.dst, inner) & (w.w > 0)
    gain = raw["w"].astype(float)[heard] / w.w[heard]
    from_left = xy[w.src[heard], 0] < BASE[1]
    out["links_from_left_minus_right"] = float(gain[from_left].mean() - gain[~from_left].mean())
    return out


PAIRS = (("lean", "L8", "R8"), ("lean_share", "L8", "R8"), ("lean_middle", "L8", "R8"),
         ("lean_middle_share", "L8", "R8"), ("territory", "L8", "R8"),
         ("territory_share", "L8", "R8"), ("links_from_left_minus_right", "L8", "R8"),
         ("answer_left_minus_right", "L8", "R8"),
         *[(k, "T", b) for k in ("sharpness", "sharpness_share", "prefer_both",
                                 "prefer_both_share", "drop_own_minus_other", "drop_own",
                                 "drop_other", "spikes")
           for b in ("M", "N", "0")],
         ("drop_own_minus_other", "M", "0"), ("sharpness_share", "M", "0"))  # fmt: skip


def judge(per: dict[str, dict[str, dict[str, dict[str, float]]]]) -> dict[str, Any]:
    """``per[rule][world][seed][metric]``. Lines Q0-Q6, B and U of the plan, per rule."""
    rules = [r for r in RULES if r in per]
    seeds = sorted(per[rules[0]]["T"])
    keys = sorted(per[rules[0]]["T"][seeds[0]])

    def col(rule: str, world: str, key: str) -> np.ndarray:
        return np.array([per[rule][world][s][key] for s in seeds], dtype=float)

    def cell(values: np.ndarray) -> list[float]:
        return [round(v, 4) for v in pilot.interval(values)]

    table, lines = {}, {}
    for r in rules:
        for wd in WORLDS:
            for k in keys:
                table[f"{k}__{r}__{wd}"] = cell(col(r, wd, k))
        for k, a, b in PAIRS:
            table[f"{k}__{r}__{a}_minus_{b}"] = cell(col(r, a, k) - col(r, b, k))

        def got(k: str, a: str, b: str, r: str = r) -> list[float]:
            return table[f"{k}__{r}__{a}_minus_{b}"]

        def divided(wd: str, r: str = r) -> bool:
            own, other = table[f"drop_own__{r}__{wd}"][0], table[f"drop_other__{r}__{wd}"][0]
            return bool(table[f"drop_own_minus_other__{r}__{wd}"][1] > 0 and own >= 2 * other)

        lines[r] = {
            "Q0_the_measure_is_sound": all(
                table[f"prefer_any_shuffled__{r}__{wd}"][0] <= SHUFFLED_AT_MOST for wd in WORLDS),
            "Q1_the_world_leaves_its_place": bool(got("lean_share", "L8", "R8")[1] > 0),
            "Q2_the_place_touched_more_gets_more_cells": bool(
                got("territory_share", "L8", "R8")[1] > 0),
            "Q3_places_make_the_division_sharper": bool(
                got("sharpness_share", "T", "M")[1] > 0
                and got("sharpness_share", "T", "N")[1] > 0),
            "Q4_silencing_costs_its_own_place": divided("T"),
            "Q5_that_division_is_grown_by_the_places": bool(
                got("drop_own_minus_other", "T", "M")[1] > 0
                and got("drop_own_minus_other", "T", "N")[1] > 0
                and got("drop_own_minus_other", "T", "0")[1] > 0),
            "Q6_the_group_matters_more_than_equally_active_cells": bool(
                table[f"drop_own_minus_control__{r}__T"][1] > 0),
            "B_the_field_is_divided_by_place_at_birth": divided("0"),
            "U_touching_without_places_also_grows_it": bool(
                got("drop_own_minus_other", "M", "0")[1] > 0),
        }
        if not lines[r]["Q0_the_measure_is_sound"]:
            # The plan: when the measure is not sound, nothing is judged. The numbers stay.
            lines[r] = {k: (v if k.startswith("Q0_") else None) for k, v in lines[r].items()}
    sound = all(v["Q0_the_measure_is_sound"] for v in lines.values())
    return {"lines": lines, "judged": sound, "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17600, 17632), metavar=("FROM", "TO"))
    ap.add_argument("--rules", nargs="+", default=list(RULES), choices=RULES)
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--rear-ms", type=int, default=rear.REAR_MS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--judge-only", action="store_true",
                    help="judge the saved summary.json again, measuring nothing")  # fmt: skip
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.judge_only:
        judged = judge(json.loads((out / "summary.json").read_text()))
        (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
        print(json.dumps({"lines": judged["lines"]}, indent=1))
        return
    seeds = list(range(*args.seeds))
    jobs = [(s, wd, r, args.reps, args.rear_ms, str(out))
            for s in seeds for r in args.rules for wd in WORLDS]  # fmt: skip
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per: dict[str, dict[str, dict[str, dict[str, float]]]] = {
        r: {wd: {} for wd in WORLDS} for r in args.rules}  # fmt: skip
    for (s, wd, r, *_), v in zip(jobs, values, strict=True):
        per[r][wd][str(s)] = v
    judged = judge(per)
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/place.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.rules != list(RULES):
        command += " --rules " + " ".join(args.rules)
    if args.reps != REPS or args.rear_ms != rear.REAR_MS:
        command += f" --reps {args.reps} --rear-ms {args.rear_ms}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp7_raised_by_place",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "rules": args.rules, "share_left": SHARE_LEFT,
                   "base": BASE, "spots": SPOTS, "middle_cols": MIDDLE_COLS,
                   "rear_ms": args.rear_ms, "gap_ms": rear.GAP_MS, "step_ms": groups.STEP_MS,
                   "event_ms": groups.EVENT_MS, "reps_per_half": args.reps, "group": rear.GROUP,
                   "prefers": rear.PREFERS, "shuffled_at_most": SHUFFLED_AT_MOST},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
