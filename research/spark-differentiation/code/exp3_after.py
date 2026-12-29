"""Numbers of experiment 3 looked at after the run (no lines were set for them).

    python code/exp3_after.py        (from research/spark-differentiation)

The shares could hide a mark that grows together with everything else, or one that is rewritten
all the time. So: the size of each part itself, and whether the difference between the two worlds
at 2 minutes is still the same one later on.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp3 import CASES, PLACE, N, load  # noqa: E402
from run import share, summary  # noqa: E402


def main() -> None:
    out = HERE.parent / "results" / "exp3"
    got, _ = load(out / "raw.npz")
    tops, seeds = (sorted({k[i] for k in got}) for i in (1, 2))
    values: dict[int, dict[str, float]] = {}
    for t in tops:
        m: dict[str, float] = {}
        both, unit = {}, None
        for c in CASES:
            a, b = (np.stack([[got[c, t, s, x][k][:, :N] for x in PLACE] for s in seeds])
                    for k in ("first", "second"))  # fmt: skip
            both[c] = (a + b) / 2
            if unit is None:  # one ruler for all moments: the spread of this wiring at 2 minutes
                unit = np.maximum(both[c].std(axis=2).mean(axis=(0, 1)), 1e-6)
            m[f"spread_{c}"] = float((both[c].std(axis=2).mean(axis=(0, 1)) / unit).mean())
        d = {c: v[:, 0] - v[:, 1] for c, v in both.items()}
        for a, b in (("two_2", "two_10"), ("two_2", "two_30"), ("two_2", "old_2"),
                     ("many_2", "many_10"), ("two_10", "many_10")):  # fmt: skip
            # ``share`` compares different lives, so only what experience sets can agree
            m[f"mark_of_{a}_in_{b}"] = share(d[a], d[b], unit)
        values[t] = m
    m = summary(values)
    (out / "after.json").write_text(json.dumps(m, indent=1) + "\n")
    for k in values[tops[0]]:
        print(f"{k:32s} {m[k]:.3f} [{m[k + '_low']:.3f}, {m[k + '_high']:.3f}]")


if __name__ == "__main__":
    main()
