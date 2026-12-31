"""Take the four rules of the thinking spec (section 4) out one at a time, on many wirings.

The 2026-12-17 comparison (``scripts/exploratory_reverberation.py``) had one wiring and four
noise seeds. This runs the same comparison, with the same way of telling "died", "still going"
and "ran away" (``classify`` there), on any number of wirings. The field is the C copy of the
runtime's field (``research/use-dependent-forgetting/code/fast.py``), spike-for-spike the
same; ``test_rules.py`` checks that a cell here equals ``exp2_cell`` there.

    python research/reverberation/code/rules.py --wirings 23000:23064 --out DIR
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
for p in ("src", "scripts", "research/use-dependent-forgetting/code"):
    if str(ROOT / p) not in sys.path:
        sys.path.insert(0, str(ROOT / p))

import exploratory_reverberation as er  # noqa: E402
import fast  # noqa: E402

from sparkbrain.runtime import FieldPhysics, stroke  # noqa: E402

BIN = er.BIN_MS
AFTER_MS = 2000
FIRST = int(math.ceil(er.STROKE_MS / BIN))  # first bin after the stroke has ended
TOTAL_MS = int(er.STROKE_MS + AFTER_MS)
LAG = 5  # bins between the two looks of ``again`` (50 ms)
NEAR = 2.5  # cells; "the next place" is within this distance
ARMS: dict[str, dict[str, float]] = {
    "all": {},
    "no_fatigue": {"fatigue_increment": 0.0},
    "no_inhibition": {"inhibition": 0.0},
    "weak_inhibition": {"inhibition": 2.0},
    "strong_inhibition": {"inhibition": 8.0},
    "no_noise": {"noise_rate_hz": 0.0},
    "no_homeostasis": {"homeo_eta": 0.0},
    "no_noise_no_homeostasis": {"noise_rate_hz": 0.0, "homeo_eta": 0.0},
    "noise_stops": {},  # the noise ends when the stroke starts
    "fast_homeostasis": {"homeo_eta": 0.002},
}


def bins(live: fast.FastLive, ms: int) -> np.ndarray:
    """Spikes per 10 ms bin x unit."""
    out = []
    left = ms
    while left > 0:
        live.run(min(BIN, left))
        out.append(live.counts.copy())
        left -= BIN
    return np.array(out)


def again(rows: np.ndarray) -> dict[str, float]:
    """Where is the firing 50 ms later? How much likelier than a unit drawn at random it is
    that the same unit fires again (``same``) and that a unit close by does (``near``).
    1: no likelier. nan if there is too little firing to say."""
    on = (rows > 0).astype(float)
    a, b = on[:-LAG], on[LAG:]
    n = rows.shape[1]
    x, y = np.arange(n) % er.WIDTH, np.arange(n) // er.WIDTH
    far = np.hypot(x[:, None] - x[None], y[:, None] - y[None])
    close = ((far > 0) & (far <= NEAR)).astype(float)
    pairs = float((a.sum(1) * b.sum(1)).sum())
    if pairs / n < 20:
        return {"same": float("nan"), "near": float("nan")}
    met = a.T @ b
    return {
        "same": float(np.trace(met)) / (pairs / n),
        "near": float((met * close).sum()) / (pairs * close.sum() / n**2),
    }


def _until(ms: int, ptr: Any, units: Any, times: Any) -> tuple[Any, Any, Any]:
    """The same kicks, but none from ``ms`` on."""
    return [min(p, ptr[ms]) for p in ptr], units, times


def cell(wiring: int, seed: int, gain: float, arm: str, warm_ms: int) -> dict[str, Any]:
    physics = replace(FieldPhysics(exc_gain=gain, inhibition=4.0), **ARMS[arm])
    total = warm_ms + TOTAL_MS + BIN
    draw = fast.draw_kicks
    if arm == "noise_stops":
        fast.draw_kicks = lambda *args: _until(warm_ms, *draw(*args))
    try:
        live = fast.FastLive(physics, 1000 + seed, None, total, wiring)
    finally:
        fast.draw_kicks = draw
    warm = bins(live, warm_ms)
    other = live.twin()
    live.inject(stroke("forward"))
    stim, ctrl = bins(live, TOTAL_MS), bins(other, TOTAL_MS)
    row = er.classify(stim, ctrl, FIRST)
    row.update(wiring=wiring, seed=seed, gain=gain, arm=arm, warm_ms=warm_ms)
    row["warm_rate_hz"] = float(warm[-100:].mean() * 1000 / BIN)
    row["stroke_spikes"] = int(stim[:FIRST].sum() - ctrl[:FIRST].sum())
    row.update(again(ctrl))
    row["pop_stim"] = stim.sum(1).astype(int).tolist()
    row["pop_ctrl"] = ctrl.sum(1).astype(int).tolist()
    row["stroke_fired"] = int(stim[:FIRST].sum())
    return row


def life(job: tuple[int, tuple[int, ...], tuple[float, ...], tuple[int, ...]]) -> list[dict]:
    wiring, seeds, gains, warms = job
    return [cell(wiring, s, g, arm, w) for w in warms for g in gains for s in seeds for arm in ARMS]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wirings", default="22900:22908")
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--gains", type=float, nargs="+", default=[2.5, 3.0, 3.5])
    ap.add_argument("--warms", type=int, nargs="+", default=[3000, 30000])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    lo, hi = map(int, a.wirings.split(":"))
    jobs = [(w, tuple(range(a.seeds)), tuple(a.gains), tuple(a.warms)) for w in range(lo, hi)]
    a.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(a.jobs) as pool, open(a.out / "rows.jsonl", "w") as fh:
        for rows in pool.map(life, jobs):
            for row in rows:
                fh.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
