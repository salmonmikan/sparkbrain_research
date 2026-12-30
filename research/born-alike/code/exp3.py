"""born-alike, experiment 3: do Sparks that choose their partners get a job by experience?

    python code/exp3.py --out results/exp3        (from research/born-alike)

48 Sparks are born alike and listen to 12 units near them. In ``own`` each keeps letting go the
inputs that seldom fire before it and tries others from the whole grid; in ``lot`` as many change,
drawn by lot; in ``fixed`` none. Every Spark lives in two worlds with the same number of touches of
each place: left and right in turn (``apart``), or both at once (``together``). Plan and lines:
../notes/exp3_plan_20261230.md.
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

from alike import KINDS, MEETINGS, Choice, answers, live, told_apart, wiring  # noqa: E402
from exp1 import LAB, Raw, again, corr  # noqa: E402
from exp2 import FIXED  # noqa: E402
from field import Net, State  # noqa: E402

ARMS = ("own", "lot", "fixed")
OWN = Choice(drop_in=3, every=5)
CHOICES = {"own": OWN, "lot": replace(OWN, by_lot=True), "fixed": None}
REACH = (128, 0)  # any exciting unit can become an input; outputs stay as they are born
CLEAR = 0.5  # a preference beyond this either way: fires at least about three times as much there


def inputs(w: Net, weights: np.ndarray) -> np.ndarray:
    """Sparks x units of the grid: the strength with which each listens to each."""
    out = np.zeros((KINDS, 128))
    for i, u in enumerate(w.born):
        e = np.nonzero(w.dst == u)[0]
        out[i, w.src[e]] = weights[e]
    return out


def listening(w: Net, s: State, new: np.ndarray) -> State:
    """The state with other inputs (Sparks x units), all else held."""
    weights = s.w.copy()
    for i, u in enumerate(w.born):
        e = np.nonzero(w.dst == u)[0]
        weights[e] = new[i, w.src[e]]
    return replace(s, w=weights)


def prefers(x: np.ndarray, born: np.ndarray) -> np.ndarray:
    """2 x Sparks: right minus left as a share of what it fires in the 240 ms after a fast touch
    (-1: only left, 1: only right; one made-up spike without preference), and that firing."""
    m = x.mean(0)[..., born].sum(1)
    left, right = m[1], m[3]
    return np.stack([(right - left) / (right + left + 1), right + left])


def one_seed(job: tuple[int, int]) -> Raw:
    topology, seed = job
    got: dict[str, list[Any]] = {}
    for n, world in enumerate(MEETINGS):
        for arm in ARMS:
            choice = CHOICES[arm]
            w = wiring(topology, True, REACH if choice else (0, 0))
            r = live(w, seed, world, FIXED, 0.0, choice=choice, lot=[topology, seed, n])
            s = r["state"]
            x = answers(w, s, LAB)
            got.setdefault(f"prefers_{arm}", []).append(prefers(x, w.born))
            got.setdefault(f"side_{arm}", []).append(s.side[w.born])
            got.setdefault(f"apart_{arm}", []).append(told_apart(x))
            got.setdefault(f"meta_{arm}", []).append([r["rate_grid"], r["rate_born"], r["peak"]])
            if arm != "own":
                continue
            chosen = inputs(w, s.w)
            got.setdefault("kept", []).append(((chosen > 0) & (inputs(w, w.w) > 0)).sum(1))
            turn = np.roll(np.arange(KINDS), 1 + (topology + seed) % (KINDS - 1))
            got.setdefault("donor", []).append(turn)
            y = answers(w, listening(w, s, chosen[turn]), LAB)
            got.setdefault("prefers_traded", []).append(prefers(y, w.born))
            got.setdefault("apart_traded", []).append(told_apart(y))
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x worlds x ... of one wiring."""
    m: dict[str, float] = {}
    for arm in (*ARMS, "traded"):
        p = r[f"prefers_{arm}"][:, :, 0]
        for v, world in enumerate(MEETINGS):
            m[f"spread_{world}_{arm}"] = p[:, v].std(-1).mean()
            m[f"specialists_{world}_{arm}"] = (np.abs(p[:, v]) > CLEAR).mean()
            m[f"again_{world}_{arm}"] = again(p[:, v])
            m[f"fires_{world}_{arm}"] = r[f"prefers_{arm}"][:, v, 1].mean()
            m[f"told_apart_{world}_{arm}"] = r[f"apart_{arm}"][:, v].mean()
        for name in ("spread", "specialists"):
            m[f"{name}_made_{arm}"] = m[f"{name}_apart_{arm}"] - m[f"{name}_together_{arm}"]
    for arm in ("lot", "fixed"):
        for name in ("spread_apart", "specialists_apart", "spread_made", "specialists_made",
                     "again_apart", "told_apart_apart"):  # fmt: skip
            m[f"{name}_own_minus_{arm}"] = m[f"{name}_own"] - m[f"{name}_{arm}"]
    donor = r["donor"].astype(int)
    for v, world in enumerate(MEETINGS):
        old, new = r["prefers_own"][:, v, 0], r["prefers_traded"][:, v, 0]
        m[f"trade_follows_partners_{world}"] = np.mean(
            [corr(a[d], b) for a, b, d in zip(old, new, donor[:, v], strict=True)])  # fmt: skip
        m[f"trade_follows_spark_{world}"] = np.mean(
            [corr(a, b) for a, b in zip(old, new, strict=True)])
        m[f"trade_partners_minus_spark_{world}"] = (
            m[f"trade_follows_partners_{world}"] - m[f"trade_follows_spark_{world}"])
        m[f"kept_{world}"] = r["kept"][:, v].mean()
        for arm in ARMS:
            m[f"rate_grid_{world}_{arm}"], m[f"rate_born_{world}_{arm}"] = (
                r[f"meta_{arm}"][:, v, :2].mean(0))
            m[f"quieting_{world}_{arm}"] = (r[f"side_{arm}"][:, v] < -CLEAR).mean()
            m[f"pushing_{world}_{arm}"] = (r[f"side_{arm}"][:, v] > CLEAR).mean()
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["prefers_own"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}
    for k in each[0]:
        v = np.array([e[k] for e in each])
        low, high = np.quantile(v[idx].mean(1), [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v.mean()), float(low), float(high)
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in ARMS))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return each, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""

    def above(*names: str) -> bool:
        return all(m[f"{name}_low"] > 0 for name in names)

    return {
        "A_experience_makes_specialists": above(
            "spread_made_own_minus_lot", "spread_made_own_minus_fixed")
        and m["spread_made_own_low"] > 0.1,
        "B_more_specialists": above(
            "specialists_apart_own_minus_lot", "specialists_apart_own_minus_fixed"),
        "C_job_goes_with_partners": above("trade_partners_minus_spark_apart"),
        "D_same_job_again": above("again_apart_own", "again_apart_own_minus_lot"),
        "G1_helps_against_lot": above("told_apart_apart_own_minus_lot"),
        "G2_helps_against_fixed": above("told_apart_apart_own_minus_fixed"),
    }  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(6251, 6299)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(83_000, 83_006)))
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
        "command": "python research/born-alike/code/exp3.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
