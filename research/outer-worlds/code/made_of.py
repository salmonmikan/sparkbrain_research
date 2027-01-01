"""Experiment 6: what are the cells' direction preferences made of?

Experiments 4 and 5 found that the two-sided world H writes a different direction into the
links of each side of the field (left side minus right side of rightward minus leftward link
strength: about 0.4 above the both-ways world), while neither the cells' preferences nor a
division of work followed clearly. Two questions, on fresh wirings, with no further life after
the rearing (``first30``, 240 s):

By hand. Fields raised in the world without direction (S) get the link direction H writes, put
in by hand: on each side, links that run the side's way are multiplied by (1 + a), links that
run against it by (1 - a), nothing above the rule's own cap, and a is chosen per field so that
the side measure of the links rises by exactly 1, 2 or 4 times 0.4.

By parts. A grown field differs from another field on the same wiring in three parts: the links
among the inner units (``in``), the links that touch a receptor (``edge``), and each unit's own
state (``self``: resting level, time constant, its side of the ledger). One part at a time is
moved from the field raised in H into the field raised in S, and from the field raised in S into
the field that was never stroked (N), and it is asked how far the map of preferences moves from
the one field's to the other's.

Every field is frozen and measured exactly as in experiment 4 (``groups.in_the_lab`` and
``groups.measure``), all fields of a wiring on the same noise and the same trials. Plan and
lines: notes/exp6_plan_20270101.md.

    python research/outer-worlds/code/made_of.py --out research/outer-worlds/results/exp6 \
        --seeds 17500 17532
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

import field  # noqa: E402
import groups  # noqa: E402
import pilot  # noqa: E402
import rear  # noqa: E402
import side_links  # noqa: E402
from field import State  # noqa: E402

THEME = "outer-worlds"
RULE = "first30"
BASE, NATURAL = "S", "H"
UNIT = 0.4  # what H wrote into the side measure of the links, above B (experiments 4 and 5)
DOSES = (0, 1, 2, 4)
SMALL = 0.25  # half of what one field's side measure of preferences swings by (about 0.5)
CAP = field.WIRE[2]
PARTS = ("in", "edge", "self")
# (name of the move, arm the part is taken from, arm it is put into)
MOVES = (("h", "nat", "d0"), ("s", "d0", "n0"))
CARRIES, MAIN = 0.25, 0.5
TOGETHER = 0.75  # 3 つの部品を足した割合の区間の上がこれより下なら、足し算にならない
WATCHED = ("lean_left_minus_right_side", "side_links", "drop_own_minus_other", "drop_own",
           "drop_other", "drop_control", "prefer_any", "prefer_both", "order_read", "spikes",
           "same_in_both_halves")  # fmt: skip


def with_and_against(w: Any, col: np.ndarray, inner: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Inner links with both ends on one side: those that run the way H strokes that side
    (rightward on the left, leftward on the right) and those that run against it."""
    among = np.isin(w.src, inner) & np.isin(w.dst, inner) & (w.w > 0)
    step = col[w.dst] - col[w.src]
    with_, against = np.zeros(len(w.w), dtype=bool), np.zeros(len(w.w), dtype=bool)
    for (lo, hi), way in zip(side_links.SIDES, (1, -1), strict=True):
        here = among & (col[w.src] >= lo) & (col[w.src] <= hi) & (col[w.dst] >= lo) & (
            col[w.dst] <= hi)  # fmt: skip
        with_ |= here & (step * way > 0)
        against |= here & (step * way < 0)
    return with_, against


def turned(w: Any, weights: np.ndarray, with_: np.ndarray, against: np.ndarray,
           a: float) -> np.ndarray:  # fmt: skip
    out = np.array(weights, dtype=float)
    out[with_] = np.minimum(out[with_] * (1 + a), CAP * w.w[with_])
    out[against] = out[against] * (1 - a)
    return out


def turn(w: Any, weights: np.ndarray, col: np.ndarray, inner: np.ndarray,
         rise: float) -> tuple[np.ndarray, float]:  # fmt: skip
    """The weights with the side measure of the links raised by ``rise``, and the a used."""
    if rise == 0:
        return np.array(weights, dtype=float), 0.0
    with_, against = with_and_against(w, col, inner)
    start = side_links.lean_of(w, weights, col, inner)

    def got(a: float) -> float:
        return side_links.lean_of(w, turned(w, weights, with_, against, a), col, inner) - start

    if got(1.0) < rise:
        raise ValueError(f"a rise of {rise} is out of reach: at most {got(1.0):.3f}")
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if got(mid) < rise else (lo, mid)
    return turned(w, weights, with_, against, hi), hi


def world_of(arm: str) -> str:
    if arm == "nat":
        return NATURAL
    return "N" if arm == "n0" or arm.startswith("s_") else BASE


def arm_path(out: str, arm: str, seed: int) -> Path:
    return Path(out) / arm / "raw" / f"{RULE}_seed{seed}_{world_of(arm)}.npz"


def with_part(w: Any, into: State, of: State, part: str, inner: np.ndarray) -> State:
    """The field ``into`` with one part taken from the field ``of`` (same wiring)."""
    if part == "self":
        return State(into.w.copy(), of.base.copy(), of.tau.copy(), of.side.copy())
    among = np.isin(w.src, inner) & np.isin(w.dst, inner)
    which = among if part == "in" else ~among
    weights = into.w.copy()
    weights[which] = of.w[which]
    return State(weights, into.base.copy(), into.tau.copy(), into.side.copy())


def one_wiring(job: tuple[int, int, int, str, tuple[int, ...]]) -> list[tuple[str, str, float]]:
    """Every arm of one wiring: (arm, path of its raw counts, the a used)."""
    seed, reps, rear_ms, out, doses = job
    w, grown = groups.grow(seed, BASE, RULE, rear_ms)
    _, natural = groups.grow(seed, NATURAL, RULE, rear_ms)
    _, newborn = groups.grow(seed, "N", RULE, rear_ms)
    inner = np.setdiff1d(np.arange(w.n), w.receptors)
    col = groups.columns(seed, w.n)
    fields: list[tuple[str, State, float]] = []
    for k in doses:
        weights, a = turn(w, grown.w, col, inner, k * UNIT)
        fields.append((f"d{k}", State(weights, grown.base, grown.tau, grown.side), a))
    fields += [("nat", natural, 0.0), ("n0", newborn, 0.0)]
    whole = {"d0": grown, "nat": natural, "n0": newborn}
    for name, of, into in MOVES:
        fields += [(f"{name}_{part}", with_part(w, whole[into], whole[of], part, inner), 0.0)
                   for part in PARTS]  # fmt: skip
    return [(arm, groups.in_the_lab(w, seed, state, reps, arm_path(out, arm, seed)), a)
            for arm, state, a in fields]  # fmt: skip


def maps(path: str) -> tuple[np.ndarray, np.ndarray]:
    """The preference of every judged inner unit, from each half of the trials."""
    raw = np.load(path)
    cols = raw["xy"][:, 0]
    seen = raw["inner"][groups.judged(cols[raw["inner"]])]
    first = groups.preference(raw["half_a"].astype(float), raw["rows_a"], cols)[seen]
    second = groups.preference(raw["half_b"][0].astype(float), raw["rows_b"], cols)[seen]
    return first, second


def moved(arm: tuple[np.ndarray, np.ndarray], start: tuple[np.ndarray, np.ndarray],
          goal: tuple[np.ndarray, np.ndarray]) -> tuple[float, float]:  # fmt: skip
    """How far the arm's map has gone from the start map to the goal map (0: it is the start's,
    1: it is the goal's), and how far apart the two maps are. One half of the trials gives the
    arm's step, the other half the direction to the goal, so that noise shared by nothing adds
    nothing; both pairings are averaged."""
    way = [goal[h] - start[h] for h in (0, 1)]
    apart = float(way[0] @ way[1])
    step = float((arm[0] - start[0]) @ way[1] + (arm[1] - start[1]) @ way[0]) / 2
    return step / apart if apart > 0 else float("nan"), apart / len(way[0])


def parts_moved(paths: dict[str, str]) -> dict[str, float]:
    """``paths[arm]`` of one wiring. For each move and part: how far the map went."""
    m = {arm: maps(p) for arm, p in paths.items()}
    out: dict[str, float] = {}
    for name, of, into in MOVES:
        for part in PARTS:
            out[f"moved__{name}_{part}"], out[f"apart__{name}"] = moved(
                m[f"{name}_{part}"], m[into], m[of])
        out[f"alike__{name}"] = float(np.corrcoef(m[of][0], m[into][1])[0, 1])
    return out


def measure(path: str) -> dict[str, float]:
    _, seed, _ = groups.tag(path)
    return groups.measure(path) | {"side_links": side_links.side_lean(Path(path), seed)}


def judge(per: dict[str, dict[str, dict[str, float]]],
          parts: dict[str, dict[str, float]]) -> dict[str, Any]:  # fmt: skip
    """``per[arm][seed][metric]`` and ``parts[seed][key]``. Lines M0-M6, N1-N2 and K0-K6 of the
    plan."""
    doses = sorted(int(a[1:]) for a in per if a[0] == "d")
    seeds = sorted(per["d0"])
    top = f"d{doses[-1]}"

    def col(arm: str, key: str) -> np.ndarray:
        return np.array([per[arm][s][key] for s in seeds], dtype=float)

    def cell(values: np.ndarray) -> list[float]:
        return [round(v, 4) for v in pilot.interval(values)]

    table: dict[str, list[float]] = {}
    for arm in per:
        for key in sorted(per[arm][seeds[0]]):
            table[f"{key}__{arm}"] = cell(col(arm, key))
        start = "n0" if world_of(arm) == "N" else "d0"
        if arm != start:
            for key in WATCHED:
                table[f"{key}__{arm}_minus_{start}"] = cell(col(arm, key) - col(start, key))
    side = "lean_left_minus_right_side"
    table[f"{side}__{top}_minus_d1"] = cell(col(top, side) - col("d1", side))
    per_unit = (col(top, side) - col("d0", side)) / doses[-1]
    table[f"{side}__per_unit_of_links__{top}"] = cell(per_unit)
    table[f"{side}__nat_minus_what_its_links_predict"] = cell(
        col("nat", side) - col("d0", side)
        - per_unit * (col("nat", "side_links") - col("d0", "side_links")) / UNIT)

    def silenced(arm: str) -> bool:
        own, other = table[f"drop_own__{arm}"][0], table[f"drop_other__{arm}"][0]
        return bool(table[f"drop_own_minus_other__{arm}"][1] > 0 and own >= 2 * other
                    and table[f"drop_own_minus_other__{arm}_minus_d0"][1] > 0)  # fmt: skip

    hand = all(abs(table[f"side_links__d{k}_minus_d0"][0] - k * UNIT) <= 0.02
               and table[f"side_links__d{k}_minus_d0"][2] - table[f"side_links__d{k}_minus_d0"][1]
               <= 0.02 for k in doses[1:])  # fmt: skip
    alive = all(0.5 <= table[f"spikes__d{k}"][0] / table["spikes__d0"][0] <= 2.0 for k in doses)
    lines = {
        "M0_the_measure_and_the_hand_are_sound": bool(
            all(0.45 <= table[f"order_shuffled__{arm}"][0] <= 0.55 for arm in per
                if world_of(arm) != "N") and hand and alive),
        "M1_link_direction_reaches_the_preferences": bool(table[f"{side}__{top}_minus_d0"][1] > 0),
        "M2_more_direction_more_preference": bool(table[f"{side}__{top}_minus_d1"][1] > 0),
        "M3_the_size_h_writes_can_be_seen": bool(table[f"{side}__d1_minus_d0"][1] > 0),
        "M4_the_size_h_writes_is_small": bool(table[f"{side}__d1_minus_d0"][2] < SMALL),
        "M5_silencing_costs_its_own_direction_at_h_size": silenced("d1"),
        "M6_silencing_costs_its_own_direction_at_the_top": silenced(top),
        "N1_h_writes_the_sides_into_the_links_again": bool(
            table["side_links__nat_minus_d0"][1] > 0),
        "N2_h_shows_in_the_preferences": bool(table[f"{side}__nat_minus_d0"][1] > 0),
    }  # fmt: skip

    def part(key: str) -> np.ndarray:
        return np.array([parts[s][key] for s in seeds], dtype=float)

    usable = {}
    for name, _, _ in MOVES:
        ok = ~np.isnan(part(f"moved__{name}_{PARTS[0]}"))
        usable[name] = ok
        table[f"apart__{name}"] = cell(part(f"apart__{name}"))
        table[f"alike__{name}"] = cell(part(f"alike__{name}"))
        total = np.zeros(int(ok.sum()))
        for p in PARTS:
            v = part(f"moved__{name}_{p}")[ok]
            total += v
            table[f"moved__{name}_{p}"] = cell(v)
        table[f"moved__{name}_all_three_added"] = cell(total)
        for i, p in enumerate(PARTS):
            for q in PARTS[i + 1:]:
                table[f"moved__{name}_{p}_minus_{q}"] = cell(
                    part(f"moved__{name}_{p}")[ok] - part(f"moved__{name}_{q}")[ok])
    lines["K0_the_maps_are_apart_enough_to_ask"] = bool(
        all(usable[name].mean() >= 0.9 and table[f"apart__{name}"][1] > 0 for name, _, _ in MOVES))
    for name, label in (("h", "the_worlds_mark"), ("s", "the_fields_own_map")):
        for p in PARTS:
            lines[f"K_{name}_{p}_carries_{label}"] = bool(table[f"moved__{name}_{p}"][1] > CARRIES)
        best = max(PARTS, key=lambda p: table[f"moved__{name}_{p}"][0])
        rest = [q for q in PARTS if q != best]

        def gap(a: str, b: str, name: str = name) -> list[float]:
            key = f"moved__{name}_{a}_minus_{b}"
            if key in table:
                return table[key]
            lo = table[f"moved__{name}_{b}_minus_{a}"]
            return [-lo[0], -lo[2], -lo[1]]

        lines[f"K_{name}_one_part_is_the_main_carrier"] = bool(
            table[f"moved__{name}_{best}"][1] > MAIN and all(gap(best, q)[1] > 0 for q in rest))
        lines[f"K_{name}_main_carrier"] = best
        lines[f"K_{name}_comes_only_from_the_parts_together"] = bool(
            table[f"moved__{name}_all_three_added"][2] < TOGETHER)
    return {"lines": lines, "judged": bool(lines["M0_the_measure_and_the_hand_are_sound"]
                                           and lines["K0_the_maps_are_apart_enough_to_ask"]),
            "mean_low_high": table}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs=2, default=(17500, 17532), metavar=("FROM", "TO"))
    ap.add_argument("--doses", type=int, nargs="+", default=list(DOSES))
    ap.add_argument("--reps", type=int, default=groups.REPS)
    ap.add_argument("--rear-ms", type=int, default=rear.REAR_MS)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--judge-only", action="store_true",
                    help="測り直さず、保存済みの summary.json から judged.json だけを書き直す")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if args.judge_only:
        saved = json.loads((out / "summary.json").read_text())
        judged = judge(saved["arms"], saved["parts"])
        (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
        print(json.dumps({"lines": judged["lines"]}, indent=1))
        return
    seeds = list(range(*args.seeds))
    jobs = [(s, args.reps, args.rear_ms, str(out), tuple(args.doses)) for s in seeds]
    with mp.get_context("spawn").Pool(args.jobs, maxtasksperchild=1) as pool:
        made = pool.map(one_wiring, jobs, chunksize=1)
        flat = [(s, arm, path, a) for s, rows in zip(seeds, made, strict=True)
                for arm, path, a in rows]  # fmt: skip
        values = pool.map(measure, [path for _, _, path, _ in flat], chunksize=1)
        parts = dict(zip(map(str, seeds), pool.map(
            parts_moved, [{arm: path for arm, path, _ in rows} for rows in made], chunksize=1),
            strict=True))  # fmt: skip
    per: dict[str, dict[str, dict[str, float]]] = {}
    for (s, arm, _, a), v in zip(flat, values, strict=True):
        per.setdefault(arm, {})[str(s)] = v | {"a": a}
    judged = judge(per, parts)
    (out / "summary.json").write_text(json.dumps({"arms": per, "parts": parts}, indent=1) + "\n")
    (out / "judged.json").write_text(json.dumps(judged, indent=1) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=HERE).stdout.strip()  # fmt: skip
    command = (f"python research/{THEME}/code/made_of.py --out {{out}} "
               f"--seeds {args.seeds[0]} {args.seeds[1]}")  # fmt: skip
    if args.doses != list(DOSES) or args.reps != groups.REPS or args.rear_ms != rear.REAR_MS:
        command += (" --doses " + " ".join(map(str, args.doses))
                    + f" --reps {args.reps} --rear-ms {args.rear_ms}")  # fmt: skip
    result = {
        "schema": "sparkbrain-result/1", "theme": THEME,
        "task": "exp6_what_preferences_are_made_of", "agent": "claude-duet",
        "command": command, "commit": commit, "seeds": seeds,
        "config": {"rule": RULE, "base_world": BASE, "natural_world": NATURAL, "unit": UNIT,
                   "doses": sorted(args.doses), "cap": CAP, "small": SMALL, "parts": PARTS,
                   "moves": MOVES, "carries": CARRIES, "main": MAIN, "together": TOGETHER,
                   "side_cols": side_links.SIDES, "left_cols": groups.LEFT_COLS,
                   "right_cols": groups.RIGHT_COLS, "rear_ms": args.rear_ms,
                   "reps_per_half": args.reps, "group": rear.GROUP, "prefers": rear.PREFERS},
        "metrics": {k: v[0] for k, v in judged["mean_low_high"].items()},
        "raw": pilot.kept([path for _, _, path, _ in flat]),
        "created": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    }  # fmt: skip
    (out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps({"lines": judged["lines"]}, indent=1))


if __name__ == "__main__":
    main()
