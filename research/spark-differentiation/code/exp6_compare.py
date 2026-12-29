"""Numbers of experiment 6 looked at after the run (no lines were set for them).

    python code/exp6_compare.py        (from research/spark-differentiation)

Does the field lean on the young more for the second place than for the first, do they stand where
the elder stood, how do their connections move from 2 to 10 minutes, how many wirings go the same
way, and does the mark hang on one role?
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp6 import CASES, YOUNG, draws  # noqa: E402
from lab import ROLES  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=HERE.parent / "results" / "exp6")
    args = ap.parse_args()
    raw = {k: v.astype(float) for k, v in np.load(args.dir / "raw.npz").items()}
    a, b, r = draws(raw)
    idx = np.random.default_rng(6).integers(0, len(a), (4000, len(a)))  # the redraws of ``draws``
    idx = np.concatenate([np.arange(len(a))[None], idx])
    p = {k: np.array([v[k] for v in a])[idx] for k in a[0]}
    m: dict[str, float] = {}

    def put(name: str, x: np.ndarray) -> None:
        low, high = np.quantile(x[1:], [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(x[0]), float(low), float(high)
        print(f"{name:56s} {m[name]:.3f} [{low:.3f}, {high:.3f}]")

    for c in CASES:
        for g in YOUNG:
            put(f"leans_second_minus_first_{g}_{c}",
                r[f"leans_second_{g}_{c}"] - r[f"leans_first_{g}_{c}"])  # fmt: skip
        put(f"lost_guarded_minus_elder_{c}", r[f"lost_guarded_{c}"] - r[f"lost_elder_{c}"])
        put(f"leans_second_guarded_minus_first_elder_{c}",
            r[f"leans_second_guarded_{c}"] - r[f"leans_first_elder_{c}"])  # fmt: skip
        for x, y in (("replace", "both"), ("guarded", "replace")):
            for name in ("out", "lost", "lost_second"):
                n = sum(v[f"{name}_{x}_{c}"] > v[f"{name}_{y}_{c}"] for v in b)
                m[f"wirings_{name}_{x}_above_{y}_{c}"] = float(n)
                print(c, name, x, "above", y, "in", n, "of", len(b), "wirings")
        for g in ("replace", "guarded"):
            n = sum(v[f"lost_second_{g}_{c}"] > 0 for v in b)
            m[f"wirings_lean_second_{g}_{c}"] = float(n)
            print(c, g, "leans to the second in", n, "of", len(b), "wirings")
    for g in YOUNG:
        put(f"out_{g}_10_minus_2", r[f"out_{g}_after_10"] - r[f"out_{g}_after_2"])
        put(f"lost_{g}_10_minus_2", r[f"lost_{g}_after_10"] - r[f"lost_{g}_after_2"])
    for j, role in enumerate(ROLES):
        start = p["start"][0].mean(0)
        w0 = np.where(np.arange(len(start)) == j, 0, 1 / np.maximum(start, 1e-3))
        t = {k: (v.mean(1) * w0).sum(-1) for k, v in p.items()}
        for x, y in (("replace", "both"), ("guarded", "replace")):
            gap = t[f"start_in_second_{x}_after_10"] - t[f"start_in_second_{y}_after_10"]
            put(f"mark_in_second_{x}_minus_{y}_without_{role}_after_10", gap / t["start"])
    (args.dir / "compare.json").write_text(json.dumps(m, indent=1) + "\n")


if __name__ == "__main__":
    main()
