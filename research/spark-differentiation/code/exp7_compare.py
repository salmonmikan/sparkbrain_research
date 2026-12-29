"""Numbers of experiment 7 looked at after the run (no lines were set for them).

    python code/exp7_compare.py        (from research/spark-differentiation)

How much of the cost comes from the births and how much from the guard, how far one twin stands in
for the other, and how many wirings go the same way?
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp7 import CASES, FIELDS, YOUNG, draws  # noqa: E402

COSTS = ("mark_in_first_old", "bias_first", "mark_in_first_elder", "leans_first_elder", "answer")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", type=Path, default=HERE.parent / "results" / "exp7")
    args = ap.parse_args()
    raw = {k: v.astype(float) for k, v in np.load(args.dir / "raw.npz").items()}
    _, b, r = draws(raw)
    m: dict[str, float] = {}

    def put(name: str, x: np.ndarray) -> None:
        low, high = np.quantile(x[1:], [0.025, 0.975])
        m[name], m[f"{name}_low"], m[f"{name}_high"] = float(x[0]), float(low), float(high)
        print(f"{name:56s} {m[name]:.3f} [{low:.3f}, {high:.3f}]")

    def count(name: str, hits: list[bool]) -> None:
        m[f"wirings_{name}"] = float(sum(hits))
        print(f"{name}: {sum(hits)} of {len(hits)} wirings")

    for c in CASES:
        for x in COSTS:
            for p, q in (("both", "none"), ("kept", "both"), ("kept", "none")):
                put(f"{x}_{p}_minus_{q}_{c}", r[f"{x}_{p}_{c}"] - r[f"{x}_{q}_{c}"])
        put(f"first_twins_kept_minus_none_{c}",
            r[f"leans_first_twins_kept_{c}"] - r[f"leans_first_twins_none_{c}"])  # fmt: skip
        for g in YOUNG:
            # what is lost with both twins silent, beyond what is lost with one or the other silent
            put(f"shared_{g}_{c}", r[f"lost_twins_{g}_{c}"] - r[f"lost_elder_{g}_{c}"]
                - r[f"lost_young_{g}_{c}"])  # fmt: skip
            put(f"lost_young_alone_minus_beside_{g}_{c}",
                r[f"lost_young_alone_{g}_{c}"] - r[f"lost_young_{g}_{c}"])  # fmt: skip
            for t in ("", "_alone"):
                count(f"young{t}_lean_to_the_second_{g}_{c}",
                      [v[f"lost_second_young{t}_{g}_{c}"] > v[f"lost_first_young{t}_{g}_{c}"]
                       for v in b])  # fmt: skip
        for g in FIELDS:
            count(f"elder_lean_to_the_first_{g}_{c}",
                  [v[f"lost_first_elder_{g}_{c}"] > v[f"lost_second_elder_{g}_{c}"]
                   for v in b])  # fmt: skip
    (args.dir / "compare.json").write_text(json.dumps(m, indent=1) + "\n")


if __name__ == "__main__":
    main()
