"""Looked at after the run (not in the plan, so not evidence): numbers that explain a line.

python research/spark-differentiation/code/after.py --raw .../results/exp1/raw.npz --out DIR
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from run import CONTRASTS, KINDS, N, again, halves, load, summary, without_answer


def grids(rows, name):
    return np.array([r["roles"][name] for r in rows])[:, :, :N]


def without_two(d: np.ndarray) -> np.ndarray:
    """The last four roles' differences without "answers more" and "leans to one side"."""
    out = np.empty((*d.shape[:2], N - 2))
    for k, x in enumerate(d):
        base = np.column_stack([np.ones(len(x)), x[:, :2]])
        out[k] = x[:, 2:] - base @ np.linalg.lstsq(base, x[:, 2:], rcond=None)[0]
    return out


def products(d: np.ndarray, late: np.ndarray, unit: np.ndarray) -> tuple[float, float]:
    x, y = d / unit, late / unit
    top = low = 0.0
    for a, b in halves(len(d)):
        top += (x[a].mean(0) * y[b].mean(0)).sum() + (x[b].mean(0) * y[a].mean(0)).sum()
        low += 2 * (x[a].mean(0) * x[b].mean(0)).sum()
    return top, low


def one(rows, cuts) -> dict[str, float]:
    m: dict[str, float] = {}
    for c, (a, b) in CONTRASTS.items():
        ends = np.stack([grids(rows, f"both|{x}|end") for x in (a, b)], 1)
        rests = np.stack([grids(rows, f"both|{x}|rested") for x in (a, b)], 1)
        d, late = (x[:, 0] - x[:, 1] for x in (ends, rests))
        unit = np.maximum(ends.std(axis=2).mean(axis=(0, 1)), 1e-6)
        m[f"kept_top_{c}"], m[f"kept_low_{c}"] = products(d, late, unit)
        m[f"beyond_answer_rested_{c}"] = float(np.mean(again(without_answer(late))[1:]))
        m[f"beyond_answer_and_side_{c}"] = float(np.mean(again(without_two(d))))
        m[f"beyond_answer_and_side_rested_{c}"] = float(np.mean(again(without_two(late))))
        if c == "side":
            m["which_leans_to_frequent"] = float(d[..., 1].mean())
    for name in ("took", "match"):
        for own in (True, False):
            use = [r for r in cuts if r[3] == name and (r[2] == r[4]) == own]
            full, cut = np.array([[r[5], r[6]] for r in use]).mean(axis=0)
            m[f"spikes_lost_{name}_{'own' if own else 'other'}"] = float(full - cut)
            m[f"spikes_full_{name}_{'own' if own else 'other'}"] = float(full)
    m["spikes_lost_took_own_minus_other"] = m["spikes_lost_took_own"] - m["spikes_lost_took_other"]
    m["spikes_lost_took_minus_match"] = m["spikes_lost_took_own"] - m["spikes_lost_match_own"]
    for arm in ("twins", "rivals"):
        x = np.stack([grids(rows, f"{arm}|{w}|end") for w in "LR"], 1)
        x = x.reshape(len(rows), 2, KINDS, 2, N)
        gap = x[..., 0, :] - x[..., 1, :]
        m[f"twin_answer_gap_{arm}"] = float(np.abs(gap[..., 0]).mean())
        m[f"newborn_answer_{arm}"] = float(x[..., 0].mean())
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    rows, cuts = load(args.raw)
    tops = sorted({r["topology"] for r in rows})
    values = {t: one([r for r in rows if r["topology"] == t], [c for c in cuts if c[0] == t])
              for t in tops}  # fmt: skip
    m = summary(values)
    draw = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    for c in CONTRASTS:  # one ratio over all wirings: no wiring can blow it up
        top, low = (np.array([values[t][f"kept_{k}_{c}"] for t in tops]) for k in ("top", "low"))
        ratio = top[draw].sum(1) / low[draw].sum(1)
        m[f"kept_pooled_{c}"] = float(top.sum() / low.sum())
        m[f"kept_pooled_{c}_low"], m[f"kept_pooled_{c}_high"] = np.quantile(ratio, [0.025, 0.975])
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "after.json").write_text(json.dumps(m, indent=1) + "\n")
    for k, v in m.items():
        if not k.endswith(("_low", "_high", "_min", "_max", "_above_0")):
            above = m.get(f"{k}_above_0", float("nan"))
            print(f"{k:42s} {v:8.3f} [{m[k + '_low']:.3f}, {m[k + '_high']:.3f}] >0: {above:.0f}")


if __name__ == "__main__":
    main()
