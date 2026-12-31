"""The same day on the runtime itself (src/sparkbrain/runtime, unchanged), next to ``Life``.

    python research/runtime-endurance/code/real.py --out OUT --arm full --wiring 41 --hours 6

About six times real time on one core. After every ten minutes of field time: do both have the
same spikes per unit, weights and Sparks? After every hour the runtime is saved to a file
with its own ``state_dict``, thrown away, and rebuilt from the file with
``from_state_dict``: the run goes on from there, so every hour after the first is also a test
of saving. Started again, it goes on from the last file (``Life`` is run again from the
start, which takes minutes).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
from day import HOUR, MINUTE, World, come
from life import ARMS, Life, Pair

from sparkbrain.runtime import LiveField, pair


class Real:
    """``LiveField`` with the two calls ``come`` needs."""

    def __init__(self, live: LiveField) -> None:
        self.live, self.counts = live, np.zeros(128)

    @property
    def t(self) -> int:
        return int(self.live.t)

    def pair(self, what: Pair, label: str = "") -> None:
        self.live.inject(pair(*what))
        self.run(26)

    def run(self, ms: int) -> None:
        for _ in range(ms):
            for _, u in self.live.step():
                if u < 128:
                    self.counts[u] += 1


def same(real: Real, life: Life) -> dict[str, bool]:
    w, use, *_ = life.state()
    links = real.live.field.connections  # in another order once rebuilt from a file
    out = {
        "spikes": bool((real.counts == life.counts).all()),
        "weights": [links[k].weight for k in life.keys] == w[: life.m].tolist(),
    }
    if life.arm.birth:
        birth = real.live.mechanisms[1]
        out["sparks"] = [(s.number, s.source, s.target) for s in birth.sparks] == [
            (s.number, s.source, s.target) for s in life.sparks
        ]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arm", default="full", choices=list(ARMS))
    ap.add_argument("--wiring", type=int, default=41)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--hours", type=int, default=6)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"{a.arm}_{a.wiring}_{a.seed}"
    saved, rows_at = a.out / f"{name}.snapshot.json", a.out / f"{name}.json"
    rows: list[dict[str, Any]] = json.loads(rows_at.read_text()) if rows_at.exists() else []
    world, life = World(a.seed), Life(ARMS[a.arm], a.seed, a.wiring)

    def load() -> Real:
        value = json.loads(saved.read_text())
        return Real(LiveField.from_state_dict(value, mechanisms=ARMS[a.arm].mechanisms()))

    real = (
        load()
        if saved.exists()
        else Real(LiveField(noise_seed=a.seed, topology_seed=a.wiring,
                            mechanisms=ARMS[a.arm].mechanisms()))
    )  # fmt: skip
    rng = {k: np.random.default_rng([a.seed, 3]) for k in ("real", "life")}
    life.run(10_000)
    start = life.t
    if real.t < start:
        real.run(10_000)
        assert same(real, life)["spikes"]
        real.counts[:] = 0
    life.counts[:] = 0
    for what, minutes in world.plan():
        for _ in range(minutes // 10):
            state = rng["life"].bit_generator.state
            for who, field in (("life", life), ("real", real)):
                if who == "real" and real.t >= life.t:  # done before it was started again
                    continue
                began = time.time()
                rng[who].bit_generator.state = state
                if what:
                    come(field, world.sets[what], what, 10 * MINUTE, rng[who])  # type: ignore
                else:
                    field.run(10 * MINUTE)
                took = time.time() - began
            hour = (life.t - start) / HOUR
            if not rows or rows[-1]["hour"] < hour:
                row = {"hour": hour, "took_s": took, "same": same(real, life)}
                if hour == int(hour):
                    began = time.time()
                    text = json.dumps(real.live.state_dict())
                    tmp = saved.with_suffix(".tmp")
                    tmp.write_text(text)
                    os.replace(tmp, saved)
                    row["save_s"], row["saved_mb"] = time.time() - began, len(text) / 1e6
                    row["inputs"] = len(real.live.input_log)
                    began = time.time()
                    real = load()
                    row["load_s"] = time.time() - began
                rows.append(row)
                rows_at.write_text(json.dumps(rows, indent=1))
                print(json.dumps(row), flush=True)
            real.counts[:] = 0
            life.counts[:] = 0
            if hour >= a.hours:
                return


if __name__ == "__main__":
    main()
