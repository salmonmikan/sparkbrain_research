"""How the field settles when it keeps running for three minutes with the rule on.

    python research/use-dependent-forgetting/code/long_run.py

An observation, not a claim: 8 noise seeds, one stroke at 3 s, then either nothing or a
stroke every 5 s. Writes firing rate and the share of faded connections (below a tenth of
the start) for each seed to results/long_run/result.json. About 30 seconds.
"""

from __future__ import annotations

import json
from multiprocessing import Pool

from life import ROOT  # sets the import path
from rule import UsePlasticity, UseRule

from sparkbrain.runtime import FieldPhysics, stroke

UNTIL_S = (5, 15, 30, 60, 120, 180)
SEEDS = range(6000, 6008)


def run(job: tuple[float | None, int, int]) -> dict[str, object]:
    from fast import FastLive

    idle, every_s, seed = job
    mech = None if idle is None else UsePlasticity(UseRule(idle=idle))
    live = FastLive(FieldPhysics(), seed, mech, UNTIL_S[-1] * 1000 + 1000)
    rates, gone, spikes, since = [], [], 0, 0
    for s in range(UNTIL_S[-1]):
        if s == 3 or (every_s and s > 3 and s % every_s == 0):
            live.inject(stroke("forward"))
        spikes += int(live.run(1000).sum())
        if s + 1 in UNTIL_S:
            rates.append(round(spikes / live.n / (s + 1 - since), 4))
            gone.append(round(float((live.rel() < 0.1).mean()), 4))
            spikes, since = 0, s + 1
    return {"idle": idle, "stroke_every_s": every_s, "seed": seed, "rate_hz": rates, "gone": gone}


def main() -> None:
    jobs = [(i, e, s) for i in (None, 1.0, 0.03) for e in (0, 5) for s in SEEDS]
    with Pool(4) as pool:
        rows = pool.map(run, jobs)
    out = ROOT / "research/use-dependent-forgetting/results/long_run"
    out.mkdir(parents=True, exist_ok=True)
    record = {"until_s": UNTIL_S, "rule_off": "idle is null", "rows": rows}
    (out / "result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for i in (None, 1.0, 0.03):
        for e in (0, 5):
            got = [r for r in rows if (r["idle"], r["stroke_every_s"]) == (i, e)]
            for k in ("rate_hz", "gone"):
                mean = [round(sum(v) / len(v), 2) for v in zip(*(r[k] for r in got), strict=True)]
                print(i, e, k, mean)


if __name__ == "__main__":
    main()
