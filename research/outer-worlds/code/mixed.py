"""Experiment 8: two kinds of input whose entrances are mixed. Does a division of work grow?

Experiment 7 found that a group chosen by the place it prefers carries its own place, but the
newborn field shows the same: the skin's left and right halves are divided by the layout at
birth. Here the two inputs have no place of their own: the receptors of kind A and of kind B
lie mixed along the whole skin (LAYOUTS; the plan says which layout the main run uses and why).
A stroke touches four neighbouring receptors of one kind (the kind's members spot .. spot + 3),
in an order drawn by lot, so both kinds cover the same stretch of skin.

    T   half of the strokes of kind A, half of kind B
    A8  80% of kind A, 20% of kind B
    B8  20% of kind A, 80% of kind B
    X   the strokes of T at the same times and on the same stretches of skin, but the four
        receptors are drawn by lot from the eight of the stretch, whatever their kind
        (a world that touches as much, at the same spots, but has no kinds)
    N   not touched
    0   the field at birth (settled, no life)

The times of the strokes and the noise are the same in every world. The grown fields are frozen
and given strokes of kind A and of kind B. A first half with nothing silenced chooses the group
that prefers kind A, the group that prefers kind B and for each a control group of as many
units with the closest mean firing; a second half is run five times on the same noise (nothing
silenced, each of the four groups silenced). Plan and lines: notes/exp8_plan_20270102.md.

    python research/outer-worlds/code/mixed.py --out research/outer-worlds/results/exp8 \
        --seeds 17632 17664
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
import place  # noqa: E402
import rear  # noqa: E402
from field import Field, _d, _i, net  # noqa: E402

THEME = "outer-worlds"
WORLDS = ("T", "A8", "B8", "X", "N", "0")
RULES = place.RULES
SHARE_A = {"T": 0.5, "A8": 0.8, "B8": 0.2, "X": 0.5}
SPOTS = place.SPOTS  # a stroke touches the kind's members spot .. spot + 3
REPS = place.REPS  # per kind, spot and direction, in each half
LABS = ("whole", "no_a", "no_b", "no_control_a", "no_control_b")
SHUFFLED_AT_MOST = place.SHUFFLED_AT_MOST
NEAR = 1  # units at most this many columns and rows away are neighbours
# The kind of each receptor, from left to right (0: kind A, 1: kind B).
LAYOUTS = {
    "one": (0, 1) * 8,  # A B A B ...: B lies one receptor to the right of A all along
    "two": (0, 1, 1, 0) * 4,  # A B B A ...: both kinds are centred on the same spot
    "tm": (0, 1, 1, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0, 1, 1, 0),  # Thue-Morse: centred, finer
}
LAYOUT = "two"


def four_of(kind: int, spot: int, layout: str = LAYOUT) -> list[int]:
    """The four receptors of a stroke of this kind at this spot, from left to right."""
    members = [r for r, k in enumerate(LAYOUTS[layout]) if k == kind]
    return members[spot : spot + 4]


def strokes(seed: int, world: str, rear_ms: int = rear.REAR_MS,
            layout: str = LAYOUT) -> list[tuple[int, list[int]]]:  # fmt: skip
    """When each stroke starts and the four receptors it touches, in the order touched. The
    times are those of experiment 1 (the same draws), in every world."""
    if world in ("N", "0"):
        return []
    rng, where = np.random.default_rng([seed, 21]), np.random.default_rng([seed, 83])
    anew = np.random.default_rng([seed, 84])
    out, t = [], 0
    while t + rear.GAP_MS[1] <= rear_ms:
        _, _, lot = int(rng.integers(0, 13)), float(rng.random()), rng.permutation(4)
        spot, u = int(where.integers(0, len(SPOTS))), float(where.random())
        if world == "X":
            four = sorted(int(r) for r in 2 * spot + anew.permutation(8)[:4])
        else:
            four = four_of(0 if u < SHARE_A[world] else 1, spot, layout)
        out.append((t, [four[int(i)] for i in lot]))
        t += int(rng.integers(rear.GAP_MS[0], rear.GAP_MS[1] + 1))
    return out


def give(lab: Field, w: Any, kind: int, spot: int, direction: int, layout: str) -> np.ndarray:
    four = four_of(kind, spot, layout)
    order = four if direction == 0 else four[::-1]
    lab.lib.sim_inject(lab.ptr, 4, _d([i * float(groups.STEP_MS) for i in range(4)]),
                       _i([w.receptors[r] for r in order]), _d([pilot.CURRENT] * 4))
    return np.minimum(lab.run(groups.EVENT_MS), 255)


def choose(pref: np.ndarray, mean: np.ndarray, inner: np.ndarray,
           pool: np.ndarray) -> dict[str, np.ndarray]:  # fmt: skip
    """The GROUP that prefer kind A most, the GROUP that prefer kind B most, for each its
    control units (closest mean firing, one for one) and the rest of the inner units."""
    g = rear.groups(pref, mean, inner, pool)
    n = rear.GROUP
    return {"a": g["right"], "b": g["left"], "control_a": g["control"][:n],
            "control_b": g["control"][n:], "rest": g["rest"]}  # fmt: skip


def one_field(job: tuple[int, str, str, int, int, str, str]) -> str:
    seed, world, rule, reps, rear_ms, out, layout = job

    def made(seed: int, world: str, rear_ms: int) -> list[tuple[int, list[int]]]:
        return strokes(seed, world, rear_ms, layout)

    w, grown = groups.grow(seed, world, rule, 0 if world == "0" else rear_ms, made)
    path = Path(out) / "raw" / f"{rule}_seed{seed}_{world}.npz"
    return in_the_lab(w, seed, grown, reps, path, layout)


def in_the_lab(w: Any, seed: int, grown: Any, reps: int, path: Path, layout: str) -> str:
    """Freeze the grown field, give strokes of the two kinds, choose the groups on the first
    half and silence each on the second. Saves the raw counts to ``path``."""
    inner = np.setdiff1d(np.arange(w.n), w.receptors)

    def lab(half: int, rests: np.ndarray, mute: Any = ()) -> Field:
        total = rear.WARM_MS + len(rests) * groups.EVENT_MS + int(rests.sum())
        f = Field(w, seed + 500_000 + 100_000 * half, total, pilot.FROZEN)
        f.load(grown)
        f.mute(mute)
        f.run(rear.WARM_MS)
        return f

    rows_a, rests_a = place.trials(seed, 0, reps)
    first = lab(0, rests_a)
    half_a = np.zeros((len(rows_a), w.n), dtype=np.uint8)
    for k, (p, s, g) in enumerate(rows_a):
        half_a[k] = give(first, w, int(p), int(s), int(g), layout)
        first.run(int(rests_a[k]))
    sets = choose(place.preference(half_a.astype(float), rows_a), half_a.mean(0), inner,
                  inner[w.excit[inner]])  # fmt: skip
    rows_b, rests_b = place.trials(seed, 1, reps)
    labs = [lab(1, rests_b, mute)
            for mute in ((), sets["a"], sets["b"], sets["control_a"], sets["control_b"])]
    half_b = np.zeros((len(LABS), len(rows_b), w.n), dtype=np.uint8)
    for k, (p, s, g) in enumerate(rows_b):
        for i, f in enumerate(labs):
            half_b[i, k] = give(f, w, int(p), int(s), int(g), layout)
            f.run(int(rests_b[k]))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        path, half_a=half_a, rows_a=rows_a, half_b=half_b, rows_b=rows_b, inner=inner,
        receptors=np.array(w.receptors), w=grown.w.astype(np.float32), base=grown.base,
        xy=groups.places(seed, w.n), kinds=np.array(LAYOUTS[layout]),
        **{f"set_{k}": v for k, v in sets.items()},
    )  # fmt: skip
    return str(path)


def silenced_drop(half_b: np.ndarray, rows_b: np.ndarray, rest: np.ndarray) -> dict[str, float]:
    """How much the rest of the field answers less, per silenced group and kind of stroke, as a
    share of its answer with nothing silenced (same trials, same noise)."""
    answer = half_b[:, :, rest].astype(float).sum(2)
    out = {}
    for i, name in enumerate(LABS[1:], start=1):
        for p, kind in enumerate(("a", "b")):
            of = rows_b[:, 0] == p
            out[f"{name}__{kind}"] = float((answer[0, of] - answer[i, of]).mean()
                                           / max(answer[0, of].mean(), 1e-9))  # fmt: skip
    return out


def near_alike(pref: np.ndarray, xy: np.ndarray) -> float:
    """Do units that sit together prefer alike? The correlation, over the units, between a
    unit's preference and the mean preference of its neighbours."""
    apart = np.abs(xy[:, None, :] - xy[None, :, :]).max(2)
    near = (apart <= NEAR) & (apart > 0)
    around = np.array([pref[n].mean() if n.any() else np.nan for n in near])
    ok = ~np.isnan(around)
    return float(np.corrcoef(pref[ok], around[ok])[0, 1])


def measure(path: str) -> dict[str, float]:
    raw = np.load(path)
    rule, seed, world = place.tag(path)
    inner, rows_a, rows_b = raw["inner"], raw["rows_a"], raw["rows_b"]
    half_a, half_b = raw["half_a"].astype(float), raw["half_b"]
    whole_b = half_b[0].astype(float)
    counts, rows = np.concatenate([half_a, whole_b]), np.concatenate([rows_a, rows_b])
    answer = counts[:, inner].sum(1)
    on_a, on_b = answer[rows[:, 0] == 0].mean(), answer[rows[:, 0] == 1].mean()
    out = {"spikes": float(answer.mean()),
           "answer_a_minus_b": float((on_a - on_b) / max(answer.mean(), 1e-9))}  # fmt: skip
    xy = raw["xy"]
    rng = np.random.default_rng([seed, 94, WORLDS.index(world), RULES.index(rule)])
    mixed_a, mixed_b = rows_a.copy(), rows_b.copy()
    mixed_a[:, 0], mixed_b[:, 0] = rng.permutation(rows_a[:, 0]), rng.permutation(rows_b[:, 0])
    out["prefer_any_shuffled"] = float(sum(place.steady(
        place.preference(half_a, mixed_a)[inner], place.preference(whole_b, mixed_b)[inner])))
    for name, make in (("", lambda c: c), ("_share", lambda c: place.shares(c, inner))):
        pref = place.preference(make(counts), rows)[inner]
        pa = place.preference(make(half_a), rows_a)[inner]
        pb = place.preference(make(whole_b), rows_b)[inner]
        n_a, n_b = place.steady(pa, pb)
        out |= {f"lean{name}": float(pref.mean()),
                f"sharpness{name}": float(np.abs(pref).mean()),
                f"prefer_a{name}": n_a, f"prefer_b{name}": n_b,
                f"prefer_both{name}": min(n_a, n_b), f"prefer_any{name}": n_a + n_b,
                f"territory{name}": n_a - n_b,
                f"near_alike{name}": near_alike(pref, xy[inner]),
                f"same_in_both_halves{name}": float(np.corrcoef(pa, pb)[0, 1])}  # fmt: skip
    drop = silenced_drop(half_b, rows_b, raw["set_rest"])
    own = (drop["no_a__a"] + drop["no_b__b"]) / 2
    other = (drop["no_a__b"] + drop["no_b__a"]) / 2
    control = (drop["no_control_a__a"] + drop["no_control_b__b"]) / 2
    control_other = (drop["no_control_a__b"] + drop["no_control_b__a"]) / 2
    out |= {f"drop__{k}": v for k, v in drop.items()}
    out |= {"drop_own": own, "drop_other": other, "drop_own_minus_other": own - other,
            "drop_control": control, "drop_control_other": control_other,
            "drop_own_minus_control": own - control,
            "division_minus_control": (own - other) - (control - control_other)}  # fmt: skip
    out["b_group_minus_a_group_column"] = float(xy[raw["set_b"], 0].mean()
                                                - xy[raw["set_a"], 0].mean())  # fmt: skip
    out["group_row"] = float(xy[np.concatenate([raw["set_a"], raw["set_b"]]), 1].mean())
    w = net(seed)
    heard = np.isin(w.src, raw["receptors"]) & np.isin(w.dst, inner) & (w.w > 0)
    gain = raw["w"].astype(float)[heard] / w.w[heard]
    from_a = raw["kinds"][xy[w.src[heard], 0].astype(int)] == 0
    out["links_from_a_minus_b"] = float(gain[from_a].mean() - gain[~from_a].mean())
    return out


SIDE = ("lean", "lean_share", "territory", "territory_share", "links_from_a_minus_b",
        "answer_a_minus_b")  # fmt: skip
BOTH = ("sharpness", "sharpness_share", "prefer_both", "prefer_both_share", "prefer_any_share",
        "near_alike", "near_alike_share", "drop_own_minus_other", "drop_own", "drop_other",
        "drop_own_minus_control", "division_minus_control", "spikes")  # fmt: skip
PAIRS = (*[(k, "A8", "B8") for k in SIDE],
         *[(k, "T", b) for k in BOTH for b in ("X", "N", "0")],
         ("drop_own_minus_other", "X", "0"), ("sharpness_share", "X", "0"),
         ("near_alike_share", "X", "0"))  # fmt: skip


def judge(per: dict[str, dict[str, dict[str, dict[str, float]]]]) -> dict[str, Any]:
    """``per[rule][world][seed][metric]``. Lines Q0-Q7, B and U of the plan, per rule."""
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

        def more_than_all(k: str, r: str = r) -> bool:
            return all(got(k, "T", b)[1] > 0 for b in ("X", "N", "0"))

        lines[r] = {
            "Q0_the_measure_is_sound": all(
                table[f"prefer_any_shuffled__{r}__{wd}"][0] <= SHUFFLED_AT_MOST for wd in WORLDS),
            "Q1_the_world_leaves_its_kind": bool(got("lean_share", "A8", "B8")[1] > 0),
            "Q2_the_kind_met_more_gets_more_cells": bool(
                got("territory_share", "A8", "B8")[1] > 0),
            "Q3_kinds_make_the_cells_choosier": more_than_all("sharpness_share"),
            "Q4_silencing_costs_its_own_kind": divided("T"),
            "Q5_that_division_grew_with_the_touching": all(
                got("drop_own_minus_other", "T", b)[1] > 0 for b in ("N", "0")),
            "Q6_the_kinds_of_the_world_grew_it": bool(
                got("drop_own_minus_other", "T", "X")[1] > 0),
            "Q7_the_group_matters_more_than_equally_active_cells": bool(
                table[f"drop_own_minus_control__{r}__T"][1] > 0),
            "B_the_field_is_divided_by_kind_at_birth": divided("0"),
            "U_touching_without_kinds_also_grows_it": bool(
                got("drop_own_minus_other", "X", "0")[1] > 0),
        }
        if not lines[r]["Q0_the_measure_is_sound"]:
            # The plan: when the measure is not sound, nothing is judged. The numbers stay.
            lines[r] = {k: (v if k.startswith("Q0_") else None) for k, v in lines[r].items()}
    sound = all(v["Q0_the_measure_is_sound"] for v in lines.values())
    return {"lines": lines, "judged": sound, "mean_low_high": table}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17632, 17664), metavar=("FROM", "TO"))
    ap.add_argument("--rules", nargs="+", default=list(RULES), choices=RULES)
    ap.add_argument("--reps", type=int, default=REPS)
    ap.add_argument("--rear-ms", type=int, default=rear.REAR_MS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--worlds", nargs="+", default=list(WORLDS), choices=WORLDS,
                    help="only for tries: nothing is judged unless every world is there")
    ap.add_argument("--layout", default=LAYOUT, choices=sorted(LAYOUTS))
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
    jobs = [(s, wd, r, args.reps, args.rear_ms, str(out), args.layout)
            for s in seeds for r in args.rules for wd in args.worlds]  # fmt: skip
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        paths = pool.map(one_field, jobs, chunksize=1)
        values = pool.map(measure, paths, chunksize=1)
    per: dict[str, dict[str, dict[str, dict[str, float]]]] = {
        r: {wd: {} for wd in args.worlds} for r in args.rules}  # fmt: skip
    for (s, wd, r, *_), v in zip(jobs, values, strict=True):
        per[r][wd][str(s)] = v
    (out / "summary.json").write_text(json.dumps(per, indent=1) + "\n")
    if args.worlds != list(WORLDS):
        return
    judged = judge(per)
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/mixed.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.rules != list(RULES):
        command += " --rules " + " ".join(args.rules)
    if args.reps != REPS or args.rear_ms != rear.REAR_MS:
        command += f" --reps {args.reps} --rear-ms {args.rear_ms}"
    if args.layout != LAYOUT:
        command += f" --layout {args.layout}"
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME, "task": "exp8_entrances_mixed",
        "agent": "claude-duet", "command": command, "commit": commit, "seeds": seeds,
        "config": {"worlds": WORLDS, "rules": args.rules, "share_a": SHARE_A, "spots": SPOTS,
                   "layout": args.layout, "kinds": LAYOUTS[args.layout],
                   "near": NEAR, "rear_ms": args.rear_ms, "gap_ms": rear.GAP_MS,
                   "step_ms": groups.STEP_MS, "event_ms": groups.EVENT_MS,
                   "reps_per_half": args.reps, "group": rear.GROUP, "prefers": rear.PREFERS,
                   "shuffled_at_most": SHUFFLED_AT_MOST},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept(paths),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
