"""After the day (decided after seeing experiment 1): does the firing go on rising?

    python research/runtime-endurance/code/long.py --out OUT [--arms full] [--hours 72]

The same life as in day.py up to hour 24, then two more days made of hours like the last ones:
20 min of a set that never came before, 20 min A2, 20 min nothing. No looks: only firing,
weights and Sparks. No lines were set for this.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from day import MINUTE, World, come, draw, field_links
from life import ARMS, WINDOW, Life


def lived(args: tuple[str, int, int]) -> dict[str, Any]:
    name, wiring, hours = args
    began = time.time()
    world, life = World(wiring), Life(ARMS[name], wiring, wiring)
    rng = np.random.default_rng([wiring, 3])
    life.run(10_000)
    life.counts[:] = 0
    plan, more = world.plan(), np.random.default_rng([wiring, 4])
    for h in range(24, hours):
        world.sets[f"N{h}"] = draw(more, world.halves)
        plan += [(f"N{h}", 20), ("A2", 20), ("", 20)]
    row: dict[str, Any] = {"arm": name, "wiring": wiring, "hz": [], "weight": [], "sparks": [],
                           "top_hz": []}  # fmt: skip
    for what, minutes in plan:
        for _ in range(minutes // 10):
            if what:
                come(life, world.sets[what], what, 10 * MINUTE, rng)
            else:
                life.run(10 * MINUTE)
            row["hz"].append(round(float(life.counts.sum() / 128 / 600), 4))
            life.counts[:] = 0
            if len(row["hz"]) % 6 == 0:
                rel, _ = field_links(life)
                w0 = life.w0[life.exc]
                row["weight"].append(round(float((rel * w0).sum() / w0.sum()), 4))
                row["sparks"].append(len(life.sparks))
                row["top_hz"].append(round(life.top / 128 * 1000 / WINDOW, 2))
                life.top = 0.0
    return row | {"took_s": time.time() - began}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["full"], choices=list(ARMS))
    ap.add_argument("--wirings", type=int, nargs=2, default=[12100, 12116])
    ap.add_argument("--hours", type=int, default=72)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    todo = [(arm, w, a.hours) for arm in a.arms for w in range(*a.wirings)]
    for at in [a.out / f"{x[0]}_{x[1]}.json" for x in todo]:
        if at.exists() and len(json.loads(at.read_text())["hz"]) != a.hours * 6:
            raise SystemExit(f"{at} is not {a.hours} h long: use another --out")
    todo = [x for x in todo if not (a.out / f"{x[0]}_{x[1]}.json").exists()]
    with ProcessPoolExecutor(a.jobs) as pool:
        for r in pool.map(lived, todo):
            (a.out / f"{r['arm']}_{r['wiring']}.json").write_text(json.dumps(r) + "\n")
            print(r["arm"], r["wiring"], round(max(r["hz"]), 1), max(r["top_hz"]),
                  round(r["took_s"]), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
