"""How soon does a field get its seats? The first visits of a life of outgrow's ``long10``, with
the ears that urge each other on (``firm``) and with those that hold each other back (``firm11``).

python research/scene-or-rule/code/ears.py --seeds 15600 15624 --out OUT
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from outgrow import GAP, NEAR, PLANS, TAP, WAYS, Twice, stimuli, world

VISITS = 40  # some six minutes
ARMS = ("firm", "firm11")


def begin(args: tuple[int, str]) -> dict[str, Any]:
    """As outgrow.live does it, without the reads; only as much of a life as is looked at."""
    seed, arm = args
    plan = PLANS["long10"]
    rests, lives, _ = world(seed, plan)
    cues = [p[0] for p in stimuli(seed, 4, True)[0][:3]]
    rng = np.random.default_rng([seed, 217])
    where, wait = rng.integers(0, 4, VISITS), rng.integers(900, 1500, (VISITS, 7))
    total = 5000 + int(wait.sum()) + VISITS * (3 * TAP + 6 * (NEAR + GAP + 2))
    odd, other = rng.random((VISITS, 6)) < plan.odd, rng.integers(1, 3, (VISITS, 6))
    life = Twice(seed, WAYS[arm], total, seed)
    life.run(3000)
    for v, s in enumerate(where.tolist()):
        life.run(3 * TAP + int(wait[v, 0]))
        for k, i in enumerate([*rng.permutation(3).tolist(), *rng.permutation(3).tolist()]):
            life.touch(cues[i], f"{s}{i}:cue")
            life.run(GAP - 2)
            rest = (lives[0][s][i] + int(odd[v, k]) * int(other[v, k])) % 3
            life.touch(rests[i][rest], f"{s}{i}")
            life.run(int(wait[v, k + 1]))
    return {"seed": seed, "arm": arm, "seats_s": [round(t / 1000) for t, *_ in life.taken],
            "end_s": round(life.g.t / 1000)}  # fmt: skip


def count(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm in ARMS:
        mine = [r["seats_s"] for r in rows if r["arm"] == arm]
        fourth = sorted(x[3] if len(x) > 3 else float("inf") for x in mine)
        middle = fourth[len(fourth) // 2]
        out[arm] = {"wirings": len(mine), "no_seat": sum(not x for x in mine),
                    "four_seats": sum(len(x) > 3 for x in mine),
                    "fourth_median_s": middle if middle < float("inf") else None}  # fmt: skip
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--seeds", type=int, nargs=2, default=[15600, 15624], help="first, last + 1")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    with Pool(a.jobs) as pool:
        rows = pool.map(begin, [(s, arm) for s in range(*a.seeds) for arm in ARMS], 1)
    got = {"command": f"ears.py --seeds {a.seeds[0]} {a.seeds[1]}", **count(rows), "rows": rows}
    if a.out:
        a.out.write_text(json.dumps(got, indent=1) + "\n")
    print(json.dumps(count(rows), indent=1))


if __name__ == "__main__":
    main()
