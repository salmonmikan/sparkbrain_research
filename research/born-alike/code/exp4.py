"""born-alike, experiment 4: do Sparks that compete for partners cover both sides of one field?

    python code/exp4.py --out results/exp4        (from research/born-alike)

In experiment 3 Sparks that choose their inputs by experience became left or right Sparks, but
often most of a field took the same side. In ``room`` one unit takes no new listener once 8 Sparks
listen to it, so that they compete for partners. ``free``: no such limit (``own`` of experiment 3).
``room_lot``: with the limit, but which inputs go is drawn by lot. ``fixed``: no choice. Plan and
lines: ../notes/exp4_plan_20261230.md.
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

from alike import KINDS, answers, live, told_apart, wiring  # noqa: E402
from exp1 import LAB, Raw, again  # noqa: E402
from exp2 import FIXED  # noqa: E402
from exp3 import CLEAR, OWN, REACH, inputs, prefers  # noqa: E402

ROOM = replace(OWN, room=8)
LIVES = {"free": (OWN, "apart"), "room": (ROOM, "apart"), "fixed": (None, "apart"),
         "room_lot": (replace(ROOM, by_lot=True), "apart"),
         "room_together": (ROOM, "together")}  # fmt: skip
ENOUGH = 5  # a side is covered if at least this many of the 48 prefer it clearly


def one_seed(job: tuple[int, int]) -> Raw:
    topology, seed = job
    got: dict[str, Any] = {}
    for arm, (choice, world) in LIVES.items():
        w = wiring(topology, True, REACH if choice else (0, 0))
        r = live(w, seed, world, FIXED, 0.0, choice=choice, lot=[topology, seed, 0])
        x = answers(w, r["state"], LAB)
        got[f"prefers_{arm}"] = prefers(x, w.born)
        got[f"apart_{arm}"] = [told_apart(x), told_apart(x, w.born)]
        got[f"heard_{arm}"] = (inputs(w, r["state"].w) > 0).sum(0)
        got[f"meta_{arm}"] = [r["rate_grid"], r["rate_born"], r["peak"]]
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


def per_wiring(r: Raw) -> dict[str, float]:
    """From arrays seeds x ... of one wiring."""
    m: dict[str, float] = {}
    for arm in LIVES:
        p = r[f"prefers_{arm}"][:, 0]
        left, right = (p < -CLEAR).mean(-1), (p > CLEAR).mean(-1)
        fewer, more = np.minimum(left, right), np.maximum(left, right)
        m[f"fewer_{arm}"], m[f"more_{arm}"] = fewer.mean(), more.mean()
        m[f"specialists_{arm}"] = (left + right).mean()
        m[f"covered_{arm}"] = (fewer * KINDS >= ENOUGH - 0.5).mean()
        m[f"one_sided_{arm}"] = ((more >= 0.5) & (fewer * KINDS < 1.5)).mean()
        m[f"lean_{arm}"] = np.abs(p.mean(-1)).mean()
        m[f"spread_{arm}"] = p.std(-1).mean()
        m[f"again_{arm}"] = again(p)
        m[f"told_apart_{arm}"], m[f"read_{arm}"] = r[f"apart_{arm}"].mean(0)
        m[f"most_heard_{arm}"] = r[f"heard_{arm}"].max(-1).mean()
        m[f"rate_grid_{arm}"], m[f"rate_born_{arm}"] = r[f"meta_{arm}"][:, :2].mean(0)
    for other in ("free", "room_lot", "fixed", "room_together"):
        for name in ("fewer", "specialists", "covered", "one_sided", "lean", "told_apart", "read"):
            m[f"{name}_room_minus_{other}"] = m[f"{name}_room"] - m[f"{name}_{other}"]
    return {k: float(v) for k, v in m.items()}


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["prefers_room"])
    each = [per_wiring({k: v[t] for k, v in raw.items()}) for t in range(n)]
    idx = np.random.default_rng(1).integers(0, n, (4000, n))
    m: dict[str, float] = {}
    for k in each[0]:
        v = np.array([e[k] for e in each])
        low, high = np.quantile(v[idx].mean(1), [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v.mean()), float(low), float(high)
    m["peak_highest"] = float(max(raw[f"meta_{arm}"][..., 2].max() for arm in LIVES))
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return each, m


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""

    def above(*names: str) -> bool:
        return all(m[f"{name}_low"] > 0 for name in names)

    return {
        "A_fewer_side_grows": above("fewer_room_minus_free"),
        "B_not_room_alone": above("fewer_room_minus_room_lot", "fewer_room_minus_fixed"),
        "C_covered_in_most_fields": m["covered_room_low"] > 0.5,
        "D_still_by_experience": above("fewer_room_minus_room_together"),
        "G1_grid_tells_better": above("told_apart_room_minus_free", "told_apart_room_minus_fixed"),
        "G2_sparks_tell_better": above("read_room_minus_free", "read_room_minus_fixed"),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(6301, 6349)))
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(84_000, 84_006)))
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
        "command": "python research/born-alike/code/exp4.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)),
        "raw": [str(where.relative_to(ROOT) if where.is_relative_to(ROOT) else where)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
