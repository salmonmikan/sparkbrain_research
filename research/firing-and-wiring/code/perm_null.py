"""Chance level of the cross-seed pair decode, by shuffling the history labels per seed.

The tolerances in claims.toml lean on this: with 16 seeds, the 95th percentile of the
shuffled pair accuracy is about 0.55, so 0.5 +- 0.05 is what "chance" looks like.

    python research/firing-and-wiring/code/perm_null.py
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run as R  # noqa: E402

RAW = HERE.parent / "results/main/raw_rows.jsonl.gz"
CELLS = (
    ("g3.0_inh4", "off", "off"),
    ("g3.0_inh4", "scaled-0.1", "stim"),
    ("g3.0_inh4", "scaled-0.1", "loop"),
    ("g3.0_inh4", "scaled-0.1", "both"),
    ("g3.5_inh4", "scaled-0.1", "stim"),
    ("g3.5_inh4", "scaled-0.1", "loop"),
    ("g3.5_inh4", "scaled-0.1", "both"),
)


def main(n_shuffles: int = 300) -> None:
    rows = [json.loads(line) for line in gzip.open(RAW, "rt", encoding="utf-8")]
    rng = np.random.default_rng(0)
    for phys, rule, mode in CELLS:
        sub = [r for r in rows if r["physics"] == phys and r["rule"] == rule and r["mode"] == mode]
        seeds = sorted({r["seed"] for r in sub})
        for readout in ("delta_w", "probe_bwd", "probe_center"):
            by = {
                s: {r["history"]: np.asarray(r[readout], float) for r in sub if r["seed"] == s}
                for s in seeds
            }
            obs = R.pair_accuracy(by)
            null = []
            for _ in range(n_shuffles):
                shuffled = {
                    s: d
                    if rng.random() < 0.5
                    else {"forward": d["backward"], "backward": d["forward"]}
                    for s, d in by.items()
                }
                null.append(R.pair_accuracy(shuffled))
            null = np.asarray(null)
            print(
                f"{phys:10s} {rule:10s} {mode:4s} {readout:12s} observed={obs:.3f} "
                f"null95={np.quantile(null, 0.95):.3f} p={(null >= obs).mean():.3f}"
            )


if __name__ == "__main__":
    main()
