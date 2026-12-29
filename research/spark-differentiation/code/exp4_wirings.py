"""Why the pilot of experiment 4 looked different: chance numbers or wirings? (looked at afterwards)

python research/spark-differentiation/code/exp4_wirings.py

Reads the four raw files under results/exp4 and writes results/exp4/wirings.json. The three small
sets were made with exp4.py --wirings ... --seeds ... (the command is in each result.json).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from exp3 import load
from exp4 import CASES, parts

OUT = Path(__file__).resolve().parents[1] / "results/exp4"
SETS = {"main": ".", "pilot": "pilot", "old_wirings_new_seeds": "old_wirings_new_seeds",
        "new_wirings_old_seeds": "new_wirings_old_seeds"}  # fmt: skip


def main() -> None:
    each = {}
    for name, where in SETS.items():
        got, _ = load(OUT / where / "raw.npz")
        seeds = sorted({k[2] for k in got})
        each[name] = {t: parts(got, t, seeds) for t in sorted({k[1] for k in got})}
    each["main_and_pilot"] = each["pilot"] | each["main"]
    m: dict[str, float] = {}
    draw = np.random.default_rng(6)
    for name, p in each.items():
        weight = 1 / np.mean([v["start"] for v in p.values()], axis=0)
        pick = draw.integers(0, len(p), (4000, len(p)))
        for c in CASES[1:]:
            up, down = (np.array([(v[k + c] * weight).sum() for v in p.values()])
                        for k in ("first_in_same_", "same_"))  # fmt: skip
            key = f"{name}_first_decides_{c}"
            m[key] = float(up.sum() / down.sum())
            if len(p) >= 16:  # four wirings are too few for an interval
                low, high = np.quantile(up[pick].sum(1) / down[pick].sum(1), [0.025, 0.975])
                m[f"{key}_low"], m[f"{key}_high"] = float(low), float(high)
    (OUT / "wirings.json").write_text(json.dumps(m, indent=1) + "\n")
    for k, v in m.items():
        print(f"{k:55s}{v:.3f}")


if __name__ == "__main__":
    main()
