"""spark-differentiation, experiment 15: three generations in a field that forgets its use counts.

    python code/exp15.py --out results/exp15        (from research/spark-differentiation)

Experiment 14 looked at what keeps the links of Sparks born into an old field weak, by putting
things back by hand. Here a rule does it: how often a connection was used fades by itself, with one
time constant, for every connection alike. The lives are those of experiment 12: three parts of 2,
10 and 10 minutes, each mostly left or mostly right (all eight orders), and eight Sparks with the
same connections born at the start of each. ``keep`` is the field as it was (a count only grows).

Per rule: ``whole`` the part of the answer lost without a group, ``part{p}`` the effect of a part of
life on the side a group is needed for, ``out`` the strength of what goes out of a group, and
``trace{p}`` the effect of a part on the side the field as a whole answers more to. Plan and lines:
../notes/exp15_plan_20261231.md.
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
sys.path.insert(0, str(HERE))

from exp2 import PLACE  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp5 import born  # noqa: E402
from exp6 import strength  # noqa: E402
from exp8 import loss  # noqa: E402
from exp10 import FIRM, MINUTES, firm  # noqa: E402
from exp12 import GENERATIONS, LIVES, PARTS, there, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, ROOT, SETTLE_MS, shown  # noqa: E402

#        after how many minutes without use a count has fallen to 1/e
RULES = {"keep": np.inf, "fade": 3.0}
SIGNS = np.array([[1 if side == "L" else -1 for side in life] for life in LIVES])
Raw = dict[str, np.ndarray]


def one_seed(job: tuple[int, int]) -> Raw:
    """All lives of one wiring under one draw of noise, under both rules."""
    topology, seed = job
    w, g = wiring(topology)
    total = sum(PARTS)
    lives = {x: events(2, x, seed, total) for x in PLACE}
    got: dict[str, list[Any]] = {}

    def live(f: Field, part: int, side: str) -> list[float]:
        start = sum(PARTS[:part])
        count, peak = 0.0, 0.0
        for place in lives[side][start * BLOCK : (start + PARTS[part]) * BLOCK]:
            f.poke(place)
            count += f.run(EVERY_MS).sum()
            peak = max(peak, float(f.trace[-50:].sum() / w.n / 5.0))
        return [count / w.n / (PARTS[part] * BLOCK * EVERY_MS / 1000), peak]

    away = [g[k] for k in (*GENERATIONS, "never")]

    def grow(rule: str, f: Field, until: np.ndarray, part: int) -> None:
        if part == len(PARTS):
            s = there(f.state(), g, GENERATIONS)
            for k in GENERATIONS:
                got.setdefault(f"cut_{k}_{rule}", []).append(loss(w, s, g[k], g["old"])[0])
                got.setdefault(f"wire_{k}_{rule}", []).append(strength(w, s, g[k]))
            got.setdefault(f"use_{rule}", []).append(f.use().mean())
            return
        born(f, g[GENERATIONS[part]], np.concatenate(away[part + 1 :]))
        firm(f, until, g[GENERATIONS[part]], MINUTES, FIRM)
        for side in PLACE:
            twin, own = f.clone(), until.copy()
            meta = live(twin, part, side)
            if part == len(PARTS) - 1:
                got.setdefault(f"meta_{rule}", []).append(meta)
            grow(rule, twin, own, part + 1)

    for rule, minutes in RULES.items():
        arm = replace(ARMS["both"], use_fade_ms=minutes * 60_000.0)
        f = Field(w, seed, SETTLE_MS + total * BLOCK * EVERY_MS, arm)
        f.mute(np.concatenate(away))
        f.run(SETTLE_MS)
        grow(rule, f, np.zeros(f.m), 0)
    return {k: np.array(v, dtype=np.float32) for k, v in got.items()}


# --- numbers -------------------------------------------------------------------------------


def measures(raw: Raw, idx: np.ndarray) -> dict[str, np.ndarray]:
    """Averaged over the wirings drawn before dividing."""
    out: dict[str, np.ndarray] = {}
    for rule in RULES:
        for k in GENERATIONS:
            x = raw[f"cut_{k}_{rule}"].mean(1)[idx].mean(1)
            share = (x[..., :2] - x[..., 2:]) / x[..., :2]
            out[f"whole_{k}_{rule}"] = share.mean((1, 2))
            tilt = share[..., 0] - share[..., 1]
            for p in range(len(PARTS)):
                out[f"part{p + 1}_{k}_{rule}"] = (tilt * SIGNS[:, p]).mean(1)
            wire = raw[f"wire_{k}_{rule}"].mean((1, 2))[idx].mean(1)
            out[f"out_{k}_{rule}"] = wire[..., 1]
        x = raw[f"cut_elder_{rule}"][..., :2].mean(1)[idx].mean(1)
        lean = (x[..., 0] - x[..., 1]) / x.sum(-1)
        for p in range(len(PARTS)):
            out[f"trace{p + 1}_{rule}"] = (lean * SIGNS[:, p]).mean(1)
        out[f"answer_{rule}"] = x.mean((1, 2))
    for k in [k.removesuffix("_keep") for k in out if k.endswith("_keep")]:
        for rule in RULES:
            if rule != "keep":
                out[f"{k}_{rule}_minus_keep"] = out[f"{k}_{rule}"] - out[f"{k}_keep"]
    return out


def lines(m: dict[str, float]) -> dict[str, bool]:
    """The lines of the plan, fixed before the run."""
    return {
        "U_the_third_is_used": m["whole_third_fade_low"] > 0,
        "M_more_than_without_the_rule": m["whole_third_fade_minus_keep_low"] > 0,
        "O_its_links_grow_more": m["out_third_fade_minus_keep_low"] > 0,
        "G1_the_elder_stay_with_their_part": m["part1_elder_fade_low"] > 0,
        "G2_the_young_stay_with_their_part": m["part2_young_fade_low"] > 0,
        "G3_the_third_stay_with_their_part": m["part3_third_fade_low"] > 0,
        "C1_the_first_part_is_lost_more": m["trace1_fade_minus_keep_high"] < 0,
        "C2_the_elder_let_go": m["part1_elder_fade_minus_keep_high"] < 0,
    }


def numbers(raw: Raw) -> tuple[list[dict[str, float]], dict[str, float]]:
    n = len(raw["cut_elder_keep"])
    idx = np.random.default_rng(15).integers(0, n, (4000, n))
    idx = np.concatenate([np.arange(n)[None], idx])
    m: dict[str, float] = {}
    for k, v in measures(raw, idx).items():
        low, high = np.quantile(v[1:], [0.025, 0.975])
        m[k], m[f"{k}_low"], m[f"{k}_high"] = float(v[0]), float(low), float(high)
    each = measures(raw, np.arange(n)[:, None])
    for rule in RULES:
        m[f"field_rate_{rule}"] = float(raw[f"meta_{rule}"][..., 0].mean())
        m[f"field_peak_{rule}"] = float(raw[f"meta_{rule}"][..., 1].max())
        m[f"use_{rule}"] = float(raw[f"use_{rule}"].mean())
    for k in ("whole_third", "out_third", "part3_third", "trace1"):
        m[f"wirings_{k}"] = float((each[f"{k}_fade_minus_keep"] > 0).sum())
    m |= {f"line_{k}": float(v) for k, v in lines(m).items()}
    return [{k: round(float(v[t]), 6) for k, v in each.items()} for t in range(n)], m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(2801, 2849)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[86_100, 86_101])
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
    rows = []
    with Pool(args.workers) as pool:
        jobs = [(t, s) for t in args.wirings for s in args.seeds]
        for i, part in enumerate(pool.imap(one_seed, jobs), 1):
            rows.append(part)
            print(i, "of", len(jobs), round(time.time() - start), "s", flush=True)
    shape = (len(args.wirings), len(args.seeds))
    raw = {k: np.array([r[k] for r in rows]) for k in rows[0]}
    raw = {k: v.reshape(*shape, *v.shape[1:]) for k, v in raw.items()}
    np.savez_compressed(path, **raw)
    values, m = numbers({k: v.astype(float) for k, v in np.load(path).items()})
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    result = {
        "schema": "sparkbrain-result/1", "theme": "spark-differentiation", "agent": "claude-duet",
        "command": "python research/spark-differentiation/code/exp15.py " + " ".join(sys.argv[1:]),
        "commit": commit.stdout.strip(), "seeds": args.seeds, "wirings": args.wirings,
        "date": dt.datetime.now(dt.UTC).strftime("%Y-%m-%d"),
        "seconds": round(time.time() - start), "metrics": m,
        "per_wiring": dict(zip(map(str, args.wirings), values, strict=True)), "raw": [shown(path)],
    }  # fmt: skip
    (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
