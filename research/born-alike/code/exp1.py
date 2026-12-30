"""born-alike, experiment 1: do Sparks born alike come to do different work through experience?

    python code/exp1.py --out results/exp1        (from research/born-alike)

48 Sparks are added to the running field. All start with the same threshold, the same hold time and
a side of 0: they neither push nor quiet. In ``own`` one rule, the same for all, moves each Spark's
side by its own experience. ``lot`` puts another Spark's changes of the same life on it: as much
change, not tied to its experience. ``plus`` is today's Spark: all push, always. Work is measured
afterwards in a frozen copy. Plan and lines: ../notes/exp1_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import subprocess
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

from alike import GRID, KINDS, WORLDS, answers, live, moved, told_apart, wiring, work  # noqa: E402
from field import Rule, State  # noqa: E402

ARMS = ("own", "lot", "plus")
LAB = tuple(range(900_000, 900_024))
OTHER_LAB = tuple(range(900_100, 900_124))
CLEAR = 0.5  # a side beyond this either way counts as pushing or quieting
# one property of all born Sparks changed, the wires held: hold time in ms, threshold +, side x
LEVERS = {"again": (None, 0.0, 1.0), "hold_6": (6.0, 0.0, 1.0), "hold_54": (54.0, 0.0, 1.0),
          "easier": (None, -0.3, 1.0), "harder": (None, 0.3, 1.0),
          "flipped": (None, 0.0, -1.0)}  # fmt: skip
Raw = dict[str, np.ndarray]


def changed(s: State, born: np.ndarray, how: tuple[float | None, float, float]) -> State:
    hold, threshold, side = how
    s = State(s.w, s.base.copy(), s.tau.copy(), s.side.copy())
    s.tau[born] = s.tau[born] if hold is None else hold
    s.base[born] += threshold
    s.side[born] *= side
    return s


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring under one draw of noise. Rows: the two worlds."""
    topology, seed = job
    w = wiring(topology)
    got: dict[str, list[Any]] = {}
    for n, world in enumerate(WORLDS):
        lives = {"own": live(w, seed, world, Rule(side=True), 0.0),
                 "plus": live(w, seed, world, Rule(), 1.0)}  # fmt: skip
        turn = np.random.default_rng([topology, seed, n]).permutation(KINDS)
        lives["lot"] = live(w, seed, world, Rule(), 0.0, lives["own"]["path"][:, turn])
        for arm in ARMS:
            r = lives[arm]
            s = r["state"]
            x = answers(w, s, LAB)
            extra = x.mean(0)[..., GRID].sum(-1)
            extra = extra[1:].mean(0) - extra[0]
            got.setdefault(f"side_{arm}", []).append(s.side[w.born])
            got.setdefault(f"work_{arm}", []).append(work(w, s, LAB))
            got.setdefault(f"apart_{arm}", []).append(told_apart(x))
            got.setdefault(f"answer_{arm}", []).append([extra[:3].sum(), extra[3:].sum()])
            got.setdefault(f"meta_{arm}", []).append([r["rate_grid"], r["rate_born"], r["peak"]])
        s, side = lives["own"]["state"], lives["own"]["state"].side[w.born]
        for name, group in (("pushing", side > CLEAR), ("quieting", side < -CLEAR)):
            x = answers(w, s, LAB, w.born[group]).mean(0)[..., GRID].sum(-1)
            got.setdefault(f"without_{name}", []).append(x[1:, :3].sum(1).mean() - x[0, :3].sum())
        full = answers(w, s, LAB)
        for name, how in LEVERS.items():
            x = answers(w, changed(s, w.born, how), OTHER_LAB if name == "again" else LAB)
            got.setdefault(f"lever_{name}", []).append(
                [*moved(full, x, GRID), *moved(full, x, w.born)])  # fmt: skip
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def corr(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else 0.0


def again(x: np.ndarray) -> float:
    """Seeds x Sparks: how alike two lives are in how their Sparks differ (mean over pairs)."""
    return float(np.mean([corr(a, b) for a, b in itertools.combinations(x, 2)]))


def quarters(x: np.ndarray) -> tuple[float, float]:
    """Seeds x Sparks: work of the quarter that did most, and least, in the other half of the
    lives. Chosen by what they did, never by their properties."""
    half, k = len(x) // 2, x.shape[1] // 4
    top, low = [], []
    for a, b in ((x[:half], x[half:]), (x[half:], x[:half])):
        order = np.argsort(a.mean(0), kind="stable")
        low.append(b.mean(0)[order[:k]].mean())
        top.append(b.mean(0)[order[-k:]].mean())
    return float(np.mean(top)), float(np.mean(low))


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x worlds x ... of one wiring."""
    m: dict[str, float] = {}
    side = r["side_own"]
    m["share_pushing"] = float((side > CLEAR).mean())
    m["share_quieting"] = float((side < -CLEAR).mean())
    for arm in ("own", "lot"):
        s = r[f"side_{arm}"]
        m[f"side_again_{arm}"] = np.mean([again(s[:, v]) for v in (0, 1)])
        m[f"side_shift_again_{arm}"] = again(s[:, 0] - s[:, 1])
    for k, name in enumerate(("push", "part")):
        for arm in ARMS:
            x = r[f"work_{arm}"][..., k]
            m[f"{name}_again_{arm}"] = np.mean([again(x[:, v]) for v in (0, 1)])
            most, least = np.mean([quarters(x[:, v]) for v in (0, 1)], 0)
            m[f"{name}_most_{arm}"], m[f"{name}_least_{arm}"] = most, least
            m[f"{name}_apart_{arm}"] = most - least
            m[f"{name}_shift_again_{arm}"] = again(x[:, 0] - x[:, 1])
        for a in ("apart", "again", "shift_again"):
            m[f"{name}_{a}_own_minus_lot"] = m[f"{name}_{a}_own"] - m[f"{name}_{a}_lot"]
        m[f"{name}_side_corr"] = np.mean([corr(a, b) for a, b in zip(
            side.reshape(-1, KINDS), r["work_own"][..., k].reshape(-1, KINDS), strict=True)])
    for a in ("side_again", "side_shift_again"):
        m[f"{a}_own_minus_lot"] = m[f"{a}_own"] - m[f"{a}_lot"]
    for arm in ARMS:
        m[f"told_apart_{arm}"] = r[f"apart_{arm}"].mean()
        m[f"answer_early_{arm}"], m[f"answer_late_{arm}"] = r[f"answer_{arm}"].mean((0, 1))
        m[f"rate_grid_{arm}"], m[f"rate_born_{arm}"] = r[f"meta_{arm}"][..., :2].mean((0, 1))
        m[f"peak_{arm}"] = r[f"meta_{arm}"][..., 2].max()
    for arm in ("lot", "plus"):
        m[f"told_apart_own_minus_{arm}"] = m["told_apart_own"] - m[f"told_apart_{arm}"]
    for name in ("pushing", "quieting"):
        m[f"answer_change_without_{name}"] = (r[f"without_{name}"].mean() - m["answer_early_own"])
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["side_own"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}

    def put(name: str, value: float, redrawn: np.ndarray) -> None:
        low, high = np.quantile(redrawn, [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(value), float(low), float(high)

    for k in each[0]:
        v = np.array([e[k] for e in each])
        put(k, v.mean(), v[idx].mean(1))
    for name in LEVERS:  # a ratio of two means over the same wirings
        v = raw[f"lever_{name}"].mean((1, 2))
        for i, whose in ((0, "others"), (2, "own_firing")):
            put(f"lever_{name}_{whose}", v[:, i].mean() / v[:, i + 1].mean(),
                v[idx, i].mean(1) / v[idx, i + 1].mean(1))  # fmt: skip
    both = [e["share_pushing"] * KINDS >= 2 and e["share_quieting"] * KINDS >= 2 for e in each]
    m["wirings_with_both"] = float(sum(both))
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in ARMS))
    m |= {f"line_{k}": float(v) for k, v in lines(m, n).items()}
    return each, m


def lines(m: dict[str, float], wirings: int) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    held = max(m[f"lever_{x}_{w}_high"] for x in ("hold_6", "hold_54", "easier", "harder")
               for w in ("others", "own_firing"))  # fmt: skip

    def beats_lot(name: str) -> bool:
        return m[f"{name}_own_low"] > 0 and m[f"{name}_own_minus_lot_low"] > 0

    return {
        "L_side_is_the_lever": m["lever_flipped_others_low"] > 0.5 and held < 0.15,
        "A_they_split": (m["share_pushing_low"] > 0.05 and m["share_quieting_low"] > 0.05
                         and m["wirings_with_both"] >= 0.75 * wirings),
        "B_side_comes_back": beats_lot("side_again") and m["side_again_own_low"] > 0.3,
        "C_experience_shifts_side": beats_lot("side_shift_again"),
        "D1_opposite_work_in_an_answer": (m["part_most_own_low"] > 0
                                          and m["part_least_own_high"] < 0),
        "D2_opposite_work_at_rest": m["push_most_own_low"] > 0 and m["push_least_own_high"] < 0,
        "E1_work_comes_back_in_an_answer": beats_lot("part_again"),
        "E2_work_comes_back_at_rest": beats_lot("push_again"),
        "F1_experience_shifts_work_in_an_answer": beats_lot("part_shift_again"),
        "F2_experience_shifts_work_at_rest": beats_lot("push_shift_again"),
        "G1_helps_against_lot": m["told_apart_own_minus_lot_low"] > 0,
        "G2_helps_against_fixed": m["told_apart_own_minus_plus_low"] > 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(4201, 4249)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(81_000, 81_004)))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--check", action="store_true", help="recalculate from the raw file")
    args = ap.parse_args()
    path = args.out / "raw.npz"
    if args.check:
        _, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
        old = json.loads((args.out / "result.json").read_text())["metrics"]
        bad = [k for k in m if not np.isclose(m[k], old[k], atol=1e-6, equal_nan=True)]
        print(f"{len(m)} numbers, {len(bad)} differ", bad[:5])
        raise SystemExit(bool(bad))
    start = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    jobs, rows = [(t, s) for t in args.wirings for s in args.seeds], []
    with Pool(args.workers) as pool:
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(len(args.wirings), len(args.seeds), *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    where = path.resolve()
    result = {
        "schema": "sparkbrain-result/1", "theme": "born-alike", "agent": "claude-duet",
        "command": "python research/born-alike/code/exp1.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
