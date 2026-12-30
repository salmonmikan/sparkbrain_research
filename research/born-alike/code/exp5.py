"""born-alike, experiment 5: when experience changes midway, do Sparks take on a new job?

    python code/exp5.py --out results/exp5        (from research/born-alike)

Three places, none of them special to the program. For 2 minutes A and B are touched in turn; then
for 2 more minutes A and C (``swap``), A and B as before (``stay``), or A alone (``gone``). Sparks
choose their inputs as in ``room`` of experiment 4. ``lot``: ``swap``, but which inputs go is drawn
by lot. ``fixed``: ``swap`` without choice. Which place is A, B and C goes round with the seed. Plan
and lines: ../notes/exp5_plan_20261230.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import itertools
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

from alike import answers, live, wiring  # noqa: E402
from exp1 import LAB, Raw  # noqa: E402
from exp2 import FIXED  # noqa: E402
from exp3 import REACH  # noqa: E402
from exp4 import ROOM  # noqa: E402

PLACES = ((1, 2, 3, 4), (6, 7, 8, 9), (11, 12, 13, 14))
ROLES = tuple(itertools.permutations(range(3)))
HALF = 240  # touches in 2 minutes
LIVES = {"swap": (ROOM, "swap"), "stay": (ROOM, "stay"), "gone": (ROOM, "gone"),
         "lot": (replace(ROOM, by_lot=True), "swap"), "fixed": (None, "swap")}  # fmt: skip
MOST = 0.5  # a Spark works for a place that gets more of its firing than the two others together


def touched(a: Any, b: Any, c: Any, later: str) -> list[Any]:
    second = {"swap": c, "stay": b, "gone": ()}[later]
    return [a, b] * (HALF // 2) + [a, second] * (HALF // 2)


def shares(x: np.ndarray, born: np.ndarray) -> np.ndarray:
    """3 x Sparks: which part of what it fires after touches at A, B and C falls to each (a third of
    a made-up spike for each place, so that a silent Spark belongs to none)."""
    m = x.mean(0)[1:, :, born].sum(1)
    return (m + 1 / 3) / (m.sum(0) + 1)


def one_seed(job: tuple[int, int]) -> Raw:
    topology, seed = job
    a, b, c = (PLACES[i] for i in ROLES[seed % len(ROLES)])
    stimuli = [((), 0.0), (a, 0.0), (b, 0.0), (c, 0.0)]
    got: dict[str, Any] = {}
    for arm, (choice, later) in LIVES.items():
        w = wiring(topology, True, REACH if choice else (0, 0))
        r = live(w, seed, "", FIXED, 0.0, choice=choice, lot=[topology, seed, 0],
                 touches=touched(a, b, c, later), keep=(HALF,))  # fmt: skip
        states = (r["kept"][0], r["state"])
        got[f"shares_{arm}"] = [shares(answers(w, s, LAB, stimuli=stimuli), w.born) for s in states]
        got[f"meta_{arm}"] = [r["rate_grid"], r["rate_born"], r["peak"]]
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x ... of one wiring. ``n_`` and ``of_`` are counts, for shares of the
    Sparks that had a job at half-time; they are divided over all wirings."""
    m: dict[str, float] = {}
    for arm in LIVES:
        works = r[f"shares_{arm}"] > MOST  # seeds x half, end x A, B, C x Sparks
        for i, place in enumerate("ABC"):
            m[f"{place}_half_{arm}"], m[f"{place}_end_{arm}"] = works[:, :, i].mean((0, 2))
            m[f"{place}_gain_{arm}"] = m[f"{place}_end_{arm}"] - m[f"{place}_half_{arm}"]
        half, end = works[:, 0], works[:, 1]
        none = ~half.any(1)
        for name, was, now in (("A_keeps", half[:, 0], end[:, 0]),
                               ("B_keeps", half[:, 1], end[:, 1]),
                               ("A_to_C", half[:, 0], end[:, 2]), ("B_to_C", half[:, 1], end[:, 2]),
                               ("none_to_C", none, end[:, 2])):  # fmt: skip
            m[f"n_{name}_{arm}"], m[f"of_{name}_{arm}"] = (was & now).sum(), was.sum()
        m[f"rate_grid_{arm}"], m[f"rate_born_{arm}"] = r[f"meta_{arm}"][:, :2].mean(0)
    for other in ("stay", "gone", "lot", "fixed"):
        for name in ("A_end", "B_end", "C_end", "C_gain", "B_gain"):
            m[f"{name}_swap_minus_{other}"] = m[f"{name}_swap"] - m[f"{name}_{other}"]
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["shares_swap"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}

    def put(name: str, value: float, drawn: np.ndarray) -> None:
        low, high = np.quantile(drawn, [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(value), float(low), float(high)

    part: dict[str, tuple[float, np.ndarray]] = {}
    for k in each[0]:
        v = np.array([e[k] for e in each])
        if k.startswith("n_"):
            of = np.array([e["of_" + k[2:]] for e in each])
            part[k[2:]] = v.sum() / of.sum(), v[idx].sum(1) / of[idx].sum(1)
            put(k[2:], *part[k[2:]])
            m[f"of_{k[2:]}"] = float(of.sum())
        elif not k.startswith("of_"):
            put(k, v.mean(), v[idx].mean(1))
    for name in ("A_keeps", "B_keeps", "A_to_C", "B_to_C", "none_to_C"):
        for other in ("stay", "gone", "lot", "fixed"):
            (x, dx), (y, dy) = part[f"{name}_swap"], part[f"{name}_{other}"]
            put(f"{name}_swap_minus_{other}", x - y, dx - dy)
    (x, dx), (y, dy) = part["B_to_C_swap"], part["none_to_C_swap"]
    put("B_minus_none_to_C_swap", x - y, dx - dy)
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in LIVES))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return each, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    return {
        "A_new_job_arises": m["C_end_swap_minus_stay_low"] > 0.05,
        "B_by_own_experience": m["C_gain_swap_minus_lot_low"] > 0
        and m["C_gain_swap_minus_fixed_low"] > 0,
        "C_old_job_goes": m["B_end_swap_minus_stay_high"] < -0.05,
        "D_same_sparks_change": m["B_to_C_swap_minus_stay_low"] > 0.1,
        "E_other_job_stays": m["A_keeps_swap_minus_stay_low"] > -0.1,
        "F_replaced_not_faded": m["B_keeps_swap_minus_gone_high"] < -0.1,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(6351, 6399)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(85_000, 85_006)))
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
        "command": "python research/born-alike/code/exp5.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
