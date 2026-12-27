"""What happens when the forgetting speed is switched while the field keeps running.

    python research/use-dependent-forgetting/code/forget_switch.py

An observation, not a claim: 16 noise seeds, one stroke at the start, idle 0.03. After 90 s
the speed is switched (or not) and the field runs on to 180 s. Writes, for each seed and at
every 30 s, the firing rate of those 30 s, the share of faded connections (below a tenth of
the start) and the mean weight to results/forget_switch/result.json. Under a minute.
"""

from __future__ import annotations

import json
import math
import subprocess
from dataclasses import asdict
from multiprocessing import Pool

from life import ROOT  # sets the import path
from rule import UsePlasticity, UseRule

from sparkbrain.runtime import FieldPhysics, stroke

ARMS = {"1": (1.0, 1.0), "1 -> 0.25": (1.0, 0.25), "0.25": (0.25, 0.25), "0.25 -> 1": (0.25, 1.0)}
SEEDS = range(6100, 6116)
KEYS = ("rate_hz", "gone", "mean_weight")


def run(job: tuple[str, int]) -> dict[str, object]:
    from fast import FastLive

    arm, seed = job
    before, after = ARMS[arm]
    mech = UsePlasticity(UseRule(tau_ms=5000.0 / before, idle=0.03))
    live = FastLive(FieldPhysics(), seed, mech, 181_000)
    live.inject(stroke("forward"))
    row: dict[str, object] = {"arm": arm, "seed": seed}
    seen: dict[str, list[float]] = {k: [] for k in KEYS}
    for part in range(6):
        if part == 3:
            live.set_tau(5000.0 / after)
        spikes = int(live.run(30_000).sum())
        rel = live.rel()
        for k, v in zip(KEYS, (spikes / live.n / 30, (rel < 0.1).mean(), rel.mean()), strict=True):
            seen[k].append(round(float(v), 4))
    return row | seen


def main() -> None:
    with Pool(4) as pool:
        rows = pool.map(run, [(a, s) for a in ARMS for s in SEEDS])
    out = ROOT / "research/use-dependent-forgetting/results/forget_switch"
    out.mkdir(parents=True, exist_ok=True)
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    record = {
        "command": "python research/use-dependent-forgetting/code/forget_switch.py",
        "commit": head or "unknown",
        "seeds": list(SEEDS),
        "physics": asdict(FieldPhysics()),
        "rule": {k: str(v) if v == math.inf else v for k, v in asdict(UseRule(idle=0.03)).items()},
        "forget_before_after": ARMS,  # tau_ms = 5000 / forget
        "until_s": [30, 60, 90, 120, 150, 180],
        "switched_at_s": 90,
        "rows": rows,
    }
    (out / "result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for arm in ARMS:
        got = [r for r in rows if r["arm"] == arm]
        for k in KEYS:
            cols = list(zip(*(r[k] for r in got), strict=True))
            mean = [round(sum(c) / len(c), 2) for c in cols]
            print(f"{arm:10} {k:12} {mean}  last {min(cols[-1])}..{max(cols[-1])}")


if __name__ == "__main__":
    main()
