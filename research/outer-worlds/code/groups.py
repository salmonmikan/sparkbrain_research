"""Experiment 4: with a rule that can write direction, does a division of work grow?

Experiment 3 found a variant of the wiring rule (``first30``: a link is strengthened only at its
target's first firing after 30 ms of silence) that leaves the direction of strokes in the links.
Here the worlds of experiment 1 are lived again under that variant (and, on the same wirings,
under today's rule), plus one world whose two halves of the skin are stroked in opposite
directions (H). The grown fields are frozen and given the strokes they were raised on: the same
four receptors, left to right or right to left, counted over the whole stroke and its answer,
and averaged over strokes lying evenly on both sides of a unit, so that a preference cannot be
one for a place. A first half with nothing silenced chooses a rightward
group, a leftward group and a matched control group; a second half is run four times on the
same noise (nothing silenced, each group silenced). Plan and lines: notes/exp4_plan_20270101.md.

    python research/outer-worlds/code/groups.py --out research/outer-worlds/results/exp4 \
        --seeds 17300 17332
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

import cause  # noqa: E402
import pilot  # noqa: E402
import rear  # noqa: E402
from field import Field, _d, _i, net  # noqa: E402

from sparkbrain.runtime import FieldPhysics, LiveField  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("R", "L", "B", "H", "S", "N")
RULES = ("first30", "today")
STARTS = tuple(range(13))
REPS = 30  # per direction and start, in each half
STEP_MS = pilot.STEP_MS
EVENT_MS = 3 * STEP_MS + 100  # the four touches and 100 ms after the last: the whole answer
H_SHARE = 0.9  # in H: strokes starting at 0-5 go rightward this often, those at 7-12 leftward
JUDGED_COLS = (3, 12)  # units here have at least 4 starts evenly on both sides
LEFT_COLS, RIGHT_COLS = (3, 6), (9, 12)  # judged columns only one kind of H's strokes touches
LABS = rear.LABS


def strokes(seed: int, world: str, rear_ms: int = rear.REAR_MS) -> list[tuple[int, list[int]]]:
    """The strokes of experiment 1 (same times, receptors and draws), and world H: strokes on
    the left of the skin mostly rightward, strokes on the right mostly leftward."""
    if world != "H":
        return rear.strokes(seed, world, rear_ms)
    rng = np.random.default_rng([seed, 21])
    out, t = [], 0
    while t + rear.GAP_MS[1] <= rear_ms:
        start, u, _ = int(rng.integers(0, 13)), float(rng.random()), rng.permutation(4)
        four = [start + i for i in range(4)]
        share = H_SHARE if start <= 5 else 1 - H_SHARE if start >= 7 else 0.5
        out.append((t, four if u < share else four[::-1]))
        t += int(rng.integers(rear.GAP_MS[0], rear.GAP_MS[1] + 1))
    return out


def trials(seed: int, half: int, reps: int) -> tuple[np.ndarray, np.ndarray]:
    """Rows of (direction, start) in the order drawn by lot (0: rightward), and the rests."""
    rows = [(g, s) for g in (0, 1) for s in STARTS] * reps
    rng = np.random.default_rng([seed, 61 + half])
    order = rng.permutation(len(rows))
    rests = rng.integers(pilot.REST_MS[0], pilot.REST_MS[1] + 1, len(rows))
    return np.array(rows, dtype=np.int16)[order], rests


def preference(counts: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> np.ndarray:
    """Per unit: (rightward - leftward) over the same four receptors, in units of the spread
    within one direction at one start, averaged over the starts that lie evenly on both sides of
    the unit's own column. A unit near an edge only ever sees strokes on one side of it, where
    "rightward" is the same thing as "moving away"; with even sides that cancels. A unit with no
    such starts gets 0."""
    diff, var = [], []
    for s in STARTS:
        a = counts[(rows[:, 0] == 0) & (rows[:, 1] == s)]
        b = counts[(rows[:, 0] == 1) & (rows[:, 1] == s)]
        diff.append(a.mean(0) - b.mean(0))
        var.append((a.var(0) + b.var(0)) / 2)
    use = even_sides(cols)
    n = np.maximum(use.sum(0), 1)
    return (use * diff).sum(0) / n / np.sqrt((use * var).sum(0) / n + 1e-6)


def even_sides(cols: np.ndarray) -> np.ndarray:
    """[start, unit]: is this start used for this unit? The middle of a stroke is start + 1.5."""
    mid = np.array(STARTS)[:, None] + 1.5
    reach = np.minimum(cols - (STARTS[0] + 1.5), (STARTS[-1] + 1.5) - cols)
    return np.abs(mid - cols[None, :]) <= reach[None, :] + 1e-9


def give(lab: Field, w: Any, direction: int, start: int) -> np.ndarray:
    four = [start + i for i in range(4)]
    order = four if direction == 0 else four[::-1]
    lab.lib.sim_inject(lab.ptr, 4, _d([i * float(STEP_MS) for i in range(4)]),
                       _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
    return np.minimum(lab.run(EVENT_MS), 255)


def grow(seed: int, world: str, rule: str, rear_ms: int, made: Any = None) -> tuple[Any, Any]:
    """Live the world under the rule from birth. Returns the wiring and the grown state.
    ``made``: another maker of the world's strokes (experiment 7's worlds of places)."""
    w = net(seed)
    life = cause.living(w, seed, rear.SETTLE_MS + rear_ms, rule)
    life.run(rear.SETTLE_MS)
    at = 0
    for t, order in (made or strokes)(seed, world, rear_ms):
        life.run(t - at)
        at = t
        life.lib.sim_inject(life.ptr, 4, _d([i * float(STEP_MS) for i in range(4)]),
                            _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
    life.run(rear_ms - at)
    return w, life.state()


def one_field(job: tuple[int, str, str, int, int, str]) -> str:
    seed, world, rule, reps, rear_ms, out = job
    w, grown = grow(seed, world, rule, rear_ms)
    path = Path(out) / "raw" / f"{rule}_seed{seed}_{world}.npz"
    return in_the_lab(w, seed, grown, reps, path)


def places(seed: int, n: int) -> np.ndarray:
    """Where each unit of the wiring sits: (column, row)."""
    units = LiveField(FieldPhysics(exc_gain=3.0), noise_seed=0, topology_seed=seed).field.units
    return np.array([(units[u].x, units[u].y) for u in range(n)])


def columns(seed: int, n: int) -> np.ndarray:
    return places(seed, n)[:, 0]


def in_the_lab(w: Any, seed: int, grown: Any, reps: int, path: Path) -> str:
    """Freeze the grown field, give it the strokes, choose the groups on the first half and
    silence each on the second. Saves the raw counts to ``path``."""
    inner = np.setdiff1d(np.arange(w.n), w.receptors)

    def lab(half: int, rests: np.ndarray, mute: Any = ()) -> Field:
        total = rear.WARM_MS + len(rests) * EVENT_MS + int(rests.sum())
        f = Field(w, seed + 500_000 + 100_000 * half, total, pilot.FROZEN)
        f.load(grown)
        f.mute(mute)
        f.run(rear.WARM_MS)
        return f

    rows_a, rests_a = trials(seed, 0, reps)
    first = lab(0, rests_a)
    half_a = np.zeros((len(rows_a), w.n), dtype=np.uint8)
    for k, (g, s) in enumerate(rows_a):
        half_a[k] = give(first, w, int(g), int(s))
        first.run(int(rests_a[k]))
    xy = places(seed, w.n)
    pool = inner[w.excit[inner] & judged(xy[inner, 0])]
    sets = rear.groups(preference(half_a.astype(float), rows_a, xy[:, 0]), half_a.mean(0), inner,
                       pool)
    rows_b, rests_b = trials(seed, 1, reps)
    labs = [lab(1, rests_b, mute) for mute in ((), sets["right"], sets["left"], sets["control"])]
    half_b = np.zeros((len(LABS), len(rows_b), w.n), dtype=np.uint8)
    for k, (g, s) in enumerate(rows_b):
        for i, f in enumerate(labs):
            half_b[i, k] = give(f, w, int(g), int(s))
            f.run(int(rests_b[k]))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path, half_a=half_a, rows_a=rows_a, half_b=half_b, rows_b=rows_b, inner=inner,
        receptors=np.array(w.receptors), w=grown.w.astype(np.float32), base=grown.base,
        xy=xy,
        **{f"set_{k}": v for k, v in sets.items()},
    )  # fmt: skip
    return str(path)


def judged(cols: np.ndarray) -> np.ndarray:
    return (cols >= JUDGED_COLS[0]) & (cols <= JUDGED_COLS[1])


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
    x, y, start = counts[:, inner], rows[:, 0], rows[:, 1]
    rng = np.random.default_rng([seed, 71, WORLDS.index(world), RULES.index(rule)])
    answer = x.sum(1)
    out = {
        "order_read": pilot.within(x, y, start, rng, places=STARTS),
        "order_read_far": pilot.across(x, y, start, [STARTS[:6], STARTS[6:]]),
        "order_shuffled": pilot.within(x, y, start, rng, shuffle=True, places=STARTS),
        "spikes": float(answer.mean()),
        "answer_right_minus_left": float((answer[y == 0].mean() - answer[y == 1].mean())
                                         / answer.mean()),  # fmt: skip
    }
    cols = raw["xy"][:, 0]
    seen = inner[judged(cols[inner])]
    pref = preference(counts, rows, cols)[seen]
    pa, pb = preference(half_a, rows_a, cols)[seen], preference(whole_b, rows_b, cols)[seen]
    n_right = int(((pa >= rear.PREFERS) & (pb >= rear.PREFERS)).sum())
    n_left = int(((pa <= -rear.PREFERS) & (pb <= -rear.PREFERS)).sum())
    col = cols[seen]
    on_left = (col >= LEFT_COLS[0]) & (col <= LEFT_COLS[1])
    on_right = (col >= RIGHT_COLS[0]) & (col <= RIGHT_COLS[1])
    out |= {"lean": float(pref.mean()), "prefer_right": n_right, "prefer_left": n_left,
            "prefer_both": min(n_right, n_left), "prefer_any": n_right + n_left,
            "same_in_both_halves": float(np.corrcoef(pa, pb)[0, 1]),
            "lean_left_minus_right_side": float(pref[on_left].mean() - pref[on_right].mean())}
    drop = rear.silenced_drop(half_b, rows_b, raw["set_rest"])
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
    out["right_group_minus_left_group_column"] = float(r[:, 0].mean() - left[:, 0].mean())
    w = net(seed)
    among = np.isin(w.src, inner) & np.isin(w.dst, inner) & (w.w > 0)
    step = xy[w.dst, 0] - xy[w.src, 0]
    gain = raw["w"].astype(float)[among] / w.w[among]
    out["links_right_minus_left"] = float(gain[step[among] > 0].mean()
                                          - gain[step[among] < 0].mean())  # fmt: skip
    return out


PAIRS = (("lean", "R", "L"), ("answer_right_minus_left", "R", "L"),
         ("links_right_minus_left", "R", "L"),
         ("prefer_both", "B", "S"), ("prefer_both", "H", "S"), ("prefer_both", "B", "N"),
         ("drop_own_minus_other", "B", "S"), ("drop_own_minus_other", "H", "S"),
         ("drop_own_minus_other", "R", "S"),
         ("lean_left_minus_right_side", "H", "B"), ("lean_left_minus_right_side", "H", "S"),
         ("order_read", "B", "S"), ("order_read_far", "B", "S"))  # fmt: skip


def judge(per: dict[str, dict[str, dict[str, dict[str, float]]]]) -> dict[str, Any]:
    """``per[rule][world][seed][metric]``. Lines P0-P5 of the plan, per rule."""
    rules = [r for r in RULES if r in per]
    seeds = sorted(per[rules[0]]["B"])
    keys = sorted(per[rules[0]]["B"][seeds[0]])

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

        def silenced(wd: str, r: str = r) -> bool:
            own, other = table[f"drop_own__{r}__{wd}"][0], table[f"drop_other__{r}__{wd}"][0]
            return bool(table[f"drop_own_minus_other__{r}__{wd}"][1] > 0 and own >= 2 * other
                        and got("drop_own_minus_other", wd, "S")[1] > 0)  # fmt: skip

        lean = got("lean", "R", "L")
        lines[r] = {
            "P0_the_measure_is_sound": all(0.45 <= table[f"order_shuffled__{r}__{wd}"][0] <= 0.55
                                           for wd in WORLDS),  # fmt: skip
            "P1_the_world_leaves_a_mark": bool(lean[1] > 0 or lean[2] < 0),
            "P2_two_preferences_grow_in_one_field": bool(got("prefer_both", "B", "S")[1] > 0),
            "P3_each_side_takes_its_own_direction": bool(
                got("lean_left_minus_right_side", "H", "B")[1] > 0
                and got("lean_left_minus_right_side", "H", "S")[1] > 0),
            "P4_silencing_costs_its_own_direction_B": silenced("B"),
            "P5_silencing_costs_its_own_direction_H": silenced("H"),
        }
    if len(rules) == 2:
        for k, a, b in PAIRS:
            more = (col("first30", a, k) - col("first30", b, k)
                    - col("today", a, k) + col("today", b, k))  # fmt: skip
            table[f"{k}__first30_minus_today__{a}_minus_{b}"] = cell(more)
    sound = all(v["P0_the_measure_is_sound"] for v in lines.values())
    return {"lines": lines, "judged": sound, "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17300, 17332), metavar=("FROM", "TO"))
    ap.add_argument("--rules", nargs="+", default=list(RULES), choices=RULES)
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--rear-ms", type=int, default=rear.REAR_MS)
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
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
    command = (f"python research/{THEME}/code/groups.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.rules != list(RULES):
        command += " --rules " + " ".join(args.rules)
    if args.reps != REPS or args.rear_ms != rear.REAR_MS:
        command += f" --reps {args.reps} --rear-ms {args.rear_ms}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp4_division_of_work",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "rules": args.rules, "variants": cause.VARIANTS,
                   "share_right": rear.SHARE_RIGHT, "h_share": H_SHARE,
                   "left_cols": LEFT_COLS, "right_cols": RIGHT_COLS, "rear_ms": args.rear_ms,
                   "gap_ms": rear.GAP_MS, "step_ms": STEP_MS, "event_ms": EVENT_MS,
                   "reps_per_half": args.reps, "group": rear.GROUP, "prefers": rear.PREFERS,
                   "starts": STARTS},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
