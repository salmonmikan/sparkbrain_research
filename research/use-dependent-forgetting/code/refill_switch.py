"""What happens when refill is switched on or off while the field keeps running.

    python research/use-dependent-forgetting/code/refill_switch.py

An observation, not a claim: 8 wirings (71-78, used before in experiment 5) x 4 lives, the
often/rare pokes of life.py at the start. After 90 s the settings are switched (or not) and
the field runs on to 270 s. Writes, for each life and every 30 s, the firing rate of those
30 s and the gap (mean weight of the often poked place's connections minus the rarely poked
one's, in starting weights) to results/refill_switch/result.json. About 90 s on 4 cores.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict
from multiprocessing import Pool

from life import EVERY_MS, N_POKES, ROOT, SETTLE_MS, events, noise_seed, side_edges
from rule import UsePlasticity, UseRule

from sparkbrain.runtime import FieldPhysics

REFILL = {"refill_ms": 1000.0, "refill_hz": 4.0}
RULES = {  # in the runtime's words
    "use": {"idle": 0.03},  # --learn use
    "use+refill": {"idle": 0.03, **REFILL},  # --learn use --refill 4
    "full": {"idle": 0.01, "idle_use": 0.0, "tau_ms": 10_000.0, **REFILL},
    "full-refill": {"idle": 0.01, "idle_use": 0.0, "tau_ms": 10_000.0},
}  # full: --count input --idle 0.01 --forget 0.5 --refill 4
ARMS = {
    "none": (None, None),
    "use": ("use", "use"),
    "use -> use+refill": ("use", "use+refill"),
    "use -> full": ("use", "full"),
    "full": ("full", "full"),
    "full -> full-refill": ("full", "full-refill"),
}
WIRINGS, SEEDS, SIDES = tuple(range(71, 79)), (1500, 1501), ("left", "right")
PARTS, SWITCH_AT = 9, 3  # of 30 s each


def run(job: tuple[str, int, int, str]) -> dict[str, object]:
    from fast import FastLive

    arm, wiring, seed, side = job
    before, after = ARMS[arm]
    mech = None if before is None else UsePlasticity(UseRule(**RULES[before]))
    todo = events(seed, side, N_POKES)
    total = SETTLE_MS + EVERY_MS * len(todo) + PARTS * 30_000 + 1000
    live = FastLive(FieldPhysics(), noise_seed(seed), mech, total, wiring)
    live.run(SETTLE_MS)
    for schedule in todo:
        live.inject(schedule)
        live.run(EVERY_MS)
    often, rare = side_edges(side, FieldPhysics().exc_gain, wiring)
    rate, gap = [], []
    for part in range(PARTS):
        if part == SWITCH_AT and after != before:
            live.switch(UseRule(**RULES[after]))
        rate.append(round(float(live.run(30_000).sum()) / live.n / 30, 4))
        rel = live.rel()
        gap.append(round(float(rel[often].mean() - rel[rare].mean()), 4))
    return {"arm": arm, "wiring": wiring, "seed": seed, "often": side, "rate_hz": rate, "gap": gap}


def main() -> None:
    jobs = [(a, w, s, h) for w in WIRINGS for s in SEEDS for h in SIDES for a in ARMS]
    with Pool(4) as pool:
        rows = pool.map(run, jobs, chunksize=len(ARMS))
    out = ROOT / "research/use-dependent-forgetting/results/refill_switch"
    out.mkdir(parents=True, exist_ok=True)
    git = ["git", "rev-parse", "--short", "HEAD"]
    head = subprocess.run(git, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    mean = {
        arm: {
            k: [round(sum(c) / len(c), 3) for c in zip(*(r[k] for r in got), strict=True)]
            for k in ("rate_hz", "gap")
        }
        for arm in ARMS
        if (got := [r for r in rows if r["arm"] == arm])
    }
    record = {
        "command": "python research/use-dependent-forgetting/code/refill_switch.py",
        "commit": head or "unknown",
        "physics": asdict(FieldPhysics()),
        "rules": RULES,
        "before_after": ARMS,
        "until_s_after_last_poke": [30 * (k + 1) for k in range(PARTS)],
        "switched_at_s": 30 * SWITCH_AT,
        "mean": mean,
        "rows": rows,
    }
    (out / "result.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    base = {(r["wiring"], r["seed"], r["often"]): r for r in rows if r["arm"] == "none"}
    for arm, m in mean.items():
        share = [
            sum(r["rate_hz"][-1] for r in rows if r["arm"] == arm and r["wiring"] == w)
            / sum(r["rate_hz"][-1] for k, r in base.items() if k[0] == w)
            for w in WIRINGS
        ]
        print(f"{arm:20} rate {m['rate_hz']}\n{'':20} gap  {m['gap']}")
        print(f"{'':20} last 30 s / none, per wiring: {min(share):.2f}..{max(share):.2f}")


if __name__ == "__main__":
    main()
