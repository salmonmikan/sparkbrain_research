"""Looked at after experiment 5's run, no evidence: how strong are elder and young wired?

    python code/exp5_after.py --out results/exp5/after.json

Lives of the main run again (first 2 seeds of every wiring), only the weights and the firing are
read: the sum of what goes into and out of each twin, over what a newborn has at birth, and its
rate. ``elder_none`` = the elder in the field where the young ones are never born.
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from exp2 import PLACE  # noqa: E402
from exp3 import BLOCK, events  # noqa: E402
from exp5 import AFTER, born, members, wiring  # noqa: E402
from field import Field  # noqa: E402
from run import ARMS, EVERY_MS, SETTLE_MS  # noqa: E402


def one(job: tuple[int, int]) -> dict[str, list[float]]:
    topology, seed = job
    w, blocks = wiring(topology), 1 + max(AFTER) // 2
    g = members(w)
    lives = {x: events(2, x, seed, blocks) for x in PLACE}
    out: dict[str, list[float]] = {}

    def note(when: str, f: Field, group: str, rate: Any, tail: str = "") -> None:
        now, units = f.state().w, g[group]
        for name, side in (("in", w.dst), ("out", w.src)):
            k = np.isin(side, units)
            out.setdefault(f"{name}_{group}{tail}_{when}", []).append(now[k].sum() / w.w[k].sum())
        out.setdefault(f"rate_{group}{tail}_{when}", []).append(rate[units].mean())

    for a in PLACE:
        trunk = Field(w, seed, SETTLE_MS + blocks * BLOCK * EVERY_MS, ARMS["both"])
        trunk.mute([*g["elder"], *g["young"]])
        trunk.run(SETTLE_MS)
        born(trunk, g["elder"], g["young"])
        count = np.zeros(w.n)
        for place in lives[a][:BLOCK]:
            trunk.poke(place)
            count += trunk.run(EVERY_MS)
        note("start", trunk, "elder", count / (BLOCK * EVERY_MS / 1000))
        for b in PLACE:
            for young in (True, False):
                f, count = trunk.clone(), np.zeros(w.n)
                if young:
                    born(f, g["young"], [])
                for k in range(1, (blocks - 1) * BLOCK + 1):
                    f.poke(lives[b][BLOCK + k - 1])
                    count += f.run(EVERY_MS)
                    if k % BLOCK == 0 and (m := 2 * k // BLOCK) in AFTER:
                        rate = count / (k * EVERY_MS / 1000)
                        note(f"after_{m}", f, "elder", rate, "" if young else "_none")
                        if young:
                            note(f"after_{m}", f, "young", rate)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wirings", type=int, nargs="+", default=list(range(281, 305)))
    ap.add_argument("--seeds", type=int, nargs="+", default=[75_000, 75_001])
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    with Pool(args.workers) as pool:
        parts = pool.map(one, [(t, s) for t in args.wirings for s in args.seeds])
    mean = {k: round(float(np.mean([p[k] for p in parts])), 4) for k in parts[0]}
    args.out.write_text(json.dumps({"wirings": args.wirings, "seeds": args.seeds, **mean},
                                   indent=1) + "\n")  # fmt: skip
    print(json.dumps(mean, indent=1))


if __name__ == "__main__":
    main()
