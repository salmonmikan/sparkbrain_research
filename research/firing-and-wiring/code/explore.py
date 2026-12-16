"""Exploratory run that picked the learning rules (seeds 0-5, main physics only).

Kept for the record (AGENTS.md section 6, rule 8). Its numbers are not evidence; the
official run is run.py on fresh seeds 10-25. Output: notes/exp1_20261217.md.

    python research/firing-and-wiring/code/explore.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run as R  # noqa: E402

er = R.er


def main() -> None:
    seeds = range(6)
    phys = R.PHYSICS["g3.0_inh4"]
    warms = {}
    for s in seeds:
        w = er.Runner(phys, noise_seed=3000 + s)
        w.run(R.WARM_MS)
        warms[s] = w
    grid = [(False, 0.003), (False, 0.01), (False, 0.03), (True, 0.03), (True, 0.1), (True, 0.3)]
    for scaled, eta in grid:
        rule = R.Plasticity(eta=eta, scaled=scaled)
        modes = (
            ("off", "stim", "loop", "both") if eta in (0.003, 0.03) and not scaled else R.MODES[1:]
        )
        for mode in modes:
            rows = []
            for s in seeds:
                for h in ("forward", "backward"):
                    row = R.history_run(warms[s], h, mode, rule)
                    rows.append({"physics": "g3.0_inh4", "rule": "x", "seed": s, **row})
            v = list(R.summarize(rows).values())[0]
            print(
                f"scaled={scaled} eta={eta} {mode:5s} dw={v['decode_delta_w']:.2f} "
                f"bwd={v['decode_probe_bwd']:.2f} ctr={v['decode_probe_center']:.2f} "
                f"sign={v['direction_sign_accuracy']:.2f} run={v['runaway_runs']} "
                f"loop={v['loop_spikes_mean']:.0f}",
                flush=True,
            )


if __name__ == "__main__":
    main()
