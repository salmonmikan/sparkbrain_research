"""born-alike, experiment 2: does a hold time of its own give a Spark work of its own?

    python code/exp2.py --out results/exp2        (from research/born-alike)

As in experiment 1, 48 Sparks are born alike and each one's side follows its experience. Here their
inputs keep the strength they are born with, so that no single input is enough, and in ``own`` each
Spark's hold time follows its experience too. ``lot`` puts another Spark's hold times of the same
life on it. ``fixed`` holds 18 ms, all and always. Plan and lines: ../notes/exp2_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

from alike import GRID, KINDS, WORLDS, answers, live, moved, told_apart, wiring  # noqa: E402
from exp1 import LAB, OTHER_LAB, Raw, again, corr  # noqa: E402
from field import Rule, State  # noqa: E402

ARMS = ("own", "lot", "fixed")
OWN = Rule(side=True, hold=True, hold_kappa=3.0, hold_window=100.0)
FIXED = Rule(side=True)
ROLES = ("when", "pace")
LEVERS = ("again", "all_6", "all_18", "swapped")


def changed(s: State, born: np.ndarray, how: str, rng: np.random.Generator) -> State:
    """The state with other hold times, the wires, thresholds and sides held."""
    tau = s.tau.copy()
    if how == "swapped":  # the same hold times, dealt out anew
        tau[born] = rng.permutation(tau[born])
    elif how != "again":
        tau[born] = float(how.removeprefix("all_"))
    return replace(s, tau=tau)


def roles(x: np.ndarray, born: np.ndarray) -> np.ndarray:
    """2 x Sparks, from what each fires in the 240 ms after a touch. when: the mean time (ms).
    pace: how much more it adds to slow strokes than to fast touches, as a share of its firing.
    One made-up spike (at 120 ms, no preference) keeps nearly silent Sparks from jumping about."""
    m = x.mean(0)[..., born]  # stimuli x bins x Sparks
    fired = m[1:].sum((0, 1))
    at = (np.arange(12) * 20 + 10)[None, :, None]
    when = ((m[1:] * at).sum((0, 1)) + 120) / (fired + 1)
    t = m[1:].sum(1)
    return np.stack([when, (t[1] + t[3] - t[0] - t[2]) / (fired + 1)])


def one_seed(job: tuple[int, int]) -> Raw:
    topology, seed = job
    w = wiring(topology, fixed_in=True)
    got: dict[str, list[Any]] = {}
    for n, world in enumerate(WORLDS):
        own = live(w, seed, world, OWN, 0.0)
        turn = np.random.default_rng([topology, seed, n]).permutation(KINDS)
        lives = {"own": own, "fixed": live(w, seed, world, FIXED, 0.0),
                 "lot": live(w, seed, world, FIXED, 0.0,
                             holds=own["hold_path"][:, turn])}  # fmt: skip
        for arm in ARMS:
            r = lives[arm]
            x = answers(w, r["state"], LAB)
            got.setdefault(f"hold_{arm}", []).append(r["state"].tau[w.born])
            got.setdefault(f"side_{arm}", []).append(r["state"].side[w.born])
            got.setdefault(f"roles_{arm}", []).append(roles(x, w.born))
            got.setdefault(f"apart_{arm}", []).append(told_apart(x))
            got.setdefault(f"meta_{arm}", []).append([r["rate_grid"], r["rate_born"], r["peak"]])
            if arm != "own":
                continue
            rng = np.random.default_rng([topology, seed, n, 1])
            for how in LEVERS:
                s = changed(r["state"], w.born, how, rng)
                y = answers(w, s, OTHER_LAB if how == "again" else LAB)
                got.setdefault(f"lever_{how}", []).append(
                    [*moved(x, y, GRID), *moved(x, y, w.born)])  # fmt: skip
                if how == "swapped":
                    got.setdefault("apart_swapped", []).append(told_apart(y))
                    d = roles(y, w.born) - roles(x, w.born)
                    got.setdefault("swap", []).append([s.tau[w.born] - r["state"].tau[w.born], *d])
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x worlds x ... of one wiring."""
    m: dict[str, float] = {}
    q = np.quantile(r["hold_own"], [0.1, 0.5, 0.9], axis=-1).mean((1, 2))
    m["hold_low"], m["hold_middle"], m["hold_long"] = q
    m["hold_spread"] = q[2] / q[0]
    for arm in ARMS:
        things = {"hold": r[f"hold_{arm}"], "side": r[f"side_{arm}"]}
        things |= {name: r[f"roles_{arm}"][:, :, k] for k, name in enumerate(ROLES)}
        for name, x in things.items():
            m[f"{name}_again_{arm}"] = np.mean([again(x[:, v]) for v in (0, 1)])
            m[f"{name}_shift_{arm}"] = again(x[:, 0] - x[:, 1])
        for name in ROLES:
            pairs = zip(things["hold"].reshape(-1, KINDS), things[name].reshape(-1, KINDS),
                        strict=True)  # fmt: skip
            m[f"hold_with_{name}_{arm}"] = np.mean([corr(a, b) for a, b in pairs])
            m[f"{name}_sd_{arm}"] = things[name].std(-1).mean()
        m[f"told_apart_{arm}"] = r[f"apart_{arm}"].mean()
        m[f"rate_grid_{arm}"], m[f"rate_born_{arm}"] = r[f"meta_{arm}"][..., :2].mean((0, 1))
        m[f"peak_{arm}"] = r[f"meta_{arm}"][..., 2].max()
    swap = r["swap"].reshape(-1, 3, KINDS)
    for k, name in enumerate(ROLES, 1):
        m[f"swap_longer_{name}"] = np.mean([corr(d[0], d[k]) for d in swap])
    m["told_apart_swapped"] = r["apart_swapped"].mean()
    m["told_apart_own_minus_swapped"] = m["told_apart_own"] - m["told_apart_swapped"]
    for arm in ("lot", "fixed"):
        for name in ("hold", *ROLES):
            for a in ("again", "shift"):
                m[f"{name}_{a}_own_minus_{arm}"] = m[f"{name}_{a}_own"] - m[f"{name}_{a}_{arm}"]
        m[f"told_apart_own_minus_{arm}"] = m["told_apart_own"] - m[f"told_apart_{arm}"]
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["hold_own"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}
    for k in each[0]:
        v = np.array([e[k] for e in each])
        low, high = np.quantile(v[idx].mean(1), [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v.mean()), float(low), float(high)
    for name in LEVERS:  # a ratio of two means over the same wirings
        v = raw[f"lever_{name}"].mean((1, 2))
        for i, whose in ((0, "others"), (2, "own_firing")):
            k, x = f"lever_{name}_{whose}", v[idx, i].mean(1) / v[idx, i + 1].mean(1)
            low, high = np.quantile(x, [0.025, 0.975])
            m[k], m[f"{k}_low"] = float(v[:, i].mean() / v[:, i + 1].mean()), float(low)
            m[f"{k}_high"] = float(high)
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in ARMS))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return each, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""

    def beats(name: str, arms: tuple[str, ...]) -> bool:
        return m[f"{name}_own_low"] > 0 and all(m[f"{name}_own_minus_{a}_low"] > 0 for a in arms)

    both = ("lot", "fixed")
    lever = min(m["lever_all_6_others_low"], m["lever_all_6_own_firing_low"])
    return {
        "A_hold_times_spread": m["hold_spread_low"] > 2,
        "B_hold_comes_back": beats("hold_again", ("lot",)) and m["hold_again_own_low"] > 0.3,
        "C_experience_shifts_hold": beats("hold_shift", ("lot",)),
        **{f"D_{r}_comes_back_more": beats(f"{r}_again", both) for r in ROLES},
        **{f"E_{r}_shifts_more": beats(f"{r}_shift", both) for r in ROLES},
        "L_hold_is_a_lever": lever > 0.05,
        "S_who_holds_long_matters": m["lever_swapped_own_firing_low"] > 0,
        **{f"M_longer_hold_makes_{r}": m[f"swap_longer_{r}_low"] > 0 for r in ROLES},
        "G1_helps_against_lot": m["told_apart_own_minus_lot_low"] > 0,
        "G2_helps_against_fixed": m["told_apart_own_minus_fixed_low"] > 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(6201, 6249)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(82_000, 82_006)))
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
        "command": "python research/born-alike/code/exp2.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
