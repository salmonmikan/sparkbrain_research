"""Numbers of experiment 5 looked at after the run (no lines were set for them).

    python code/exp5_compare.py        (from research/spark-differentiation)

The young against the elder of the field where the young were never born, the size of the marks
whatever their shape, each role left out, and how many wirings go the same way.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp5 import cut_parts, parts, ratios, restore  # noqa: E402
from lab import ROLES  # noqa: E402


def main() -> None:
    out = HERE.parent / "results" / "exp5"
    got = restore(out / "raw.npz")
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    values, cut = [parts(got, t, seeds) for t in tops], [cut_parts(got, t, seeds) for t in tops]
    idx = np.random.default_rng(6).integers(0, len(tops), (4000, len(tops)))
    idx = np.concatenate([np.arange(len(tops))[None], idx])
    a, b = ({k: np.array([v[k] for v in x])[idx] for k in x[0]} for x in (values, cut))
    m: dict[str, float] = {}

    def put(name: str, draws: np.ndarray) -> None:
        low, high = np.quantile(draws[1:], [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(draws[0]), float(low), float(high)
        print(f"{name:52s} {m[name]:.3f} [{low:.3f}, {high:.3f}]")

    r = ratios(a, b)
    for c in ("after_2", "after_10"):
        for x in ("mark_in_second", "size_second", "first_decides"):
            for g in ("elder", "elder_none"):
                put(f"{x}_young_minus_{g}_{c}", r[f"{x}_young_{c}"] - r[f"{x}_{g}_{c}"])
        for g in ("young", "elder"):
            put(f"leans_second_minus_first_{g}_{c}",
                r[f"leans_second_{g}_{c}"] - r[f"leans_first_{g}_{c}"])  # fmt: skip
            lean = np.array([[v[f"lost_{x}_{g}_{c}"] for x in ("first", "second")] for v in cut])
            m[f"wirings_lean_first_{g}_{c}"], m[f"wirings_lean_second_{g}_{c}"] = (
                float(x) for x in (lean > 0).sum(0))  # fmt: skip
            print(c, g, "wirings that lean to the first, to the second:", (lean > 0).sum(0))
    grow = r["mark_in_second_young_after_10"] - r["mark_in_second_young_after_2"]
    put("mark_in_second_young_10_minus_2", grow)
    for j, role in enumerate(ROLES):  # does the answer hang on one role?
        start = a["start_elder"][0].mean(0)
        w0 = np.where(np.arange(len(start)) == j, 0, 1 / np.maximum(start, 1e-3))

        def total(name: str, w0: np.ndarray = w0) -> np.ndarray:
            return (a[name].mean(1) * w0).sum(-1)

        for c in ("after_2", "after_10"):
            gap = [total(f"first_in_same_{g}_{c}") / total(f"same_{g}_{c}")
                   for g in ("young", "elder")]  # fmt: skip
            put(f"first_decides_young_minus_elder_without_{role}_{c}", gap[0] - gap[1])
        gap = [total(f"start_in_second_{g}_after_2") for g in ("young", "elder")]
        put(f"mark_in_second_young_minus_elder_without_{role}_after_2",
            (gap[0] - gap[1]) / total("start_elder"))  # fmt: skip
    (out / "compare.json").write_text(json.dumps(m, indent=1) + "\n")


if __name__ == "__main__":
    main()
