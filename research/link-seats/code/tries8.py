"""The small tries before experiment 8: how fast should unused links fade (1 hour), and do the
slower field and today's field go on for 4 hours? 8 wirings that earlier experiments had already
used, so a clue and not evidence.

    python tries8.py                       recompute both tables from results/exp8/tries.npz
    python tries8.py --run slow4 --wirings 1 --cache DIR
                                           compute an arm again and compare it with the kept looks

Every arm is the field 'told' (returns.HOW); only the step of a unit's clock differs. A larger step
is a FASTER fading: 'fast4' and 'fast16' were run first by mistake.
"""

from __future__ import annotations

import argparse
from multiprocessing import Pool
from pathlib import Path

import full
import hour
import numpy as np
import returns

KEPT = Path(__file__).parents[1] / "results/exp8/tries.npz"
SEED, WIRINGS, FIRST, LAST = 5400, 8, 14401, 14440
WIDER = (0, 3, 8, 17, 26)  # 1 hour: the rounds that teach the first order
EVERY = 9  # 4 hours: it comes back every ninth round, about 20 min
LONG = [*range(13, 18), *range(22, 27)]
EARLY = [1, 2, 4, 5, 6, 7, 8]
LATE = list(range(18, 26))


def field(times: float, *more):
    """The field whose clock moves on ``times`` as far at each firing."""
    return (returns.HOW[0], (returns.FIELD[0] * times, *returns.FIELD[1:], *more))


HOUR, FOUR = 27, 107
ARMS = {
    "fast16": (HOUR, field(16)),
    "fast4": (HOUR, field(4)),
    "plain": (HOUR, field(1)),
    "slow4": (HOUR, field(1 / 4)),
    "slow16": (HOUR, field(1 / 16)),
    "again": (HOUR, field(1, 0.25)),  # plain, with the rule of experiment 7
    "slow4_4h": (FOUR, field(1 / 4)),
    "plain_4h": (FOUR, field(1)),
}


def taught(topology: int, at, rounds: int) -> list:
    """The orders of a life: new ones, and the first one again in the rounds of its return."""
    never = returns.drawn(SEED, topology, at, rounds)[False]
    back = WIDER if rounds == HOUR else range(0, rounds, EVERY)
    return [never[0] if i in back else order for i, order in enumerate(never)]


def leads(looks, orders):
    """Lead of the first order before each round, and how much each round put in, in points."""
    lead = hour.leads(looks, orders) * 100
    return hour.first(looks, orders) * 100, lead[..., 1] - lead[..., 0]


def tables(kept) -> str:
    lines = ["1 hour    just after   left   new, early   new, late"]
    for arm, (rounds, _) in ARMS.items():
        if rounds == HOUR:
            first, put = leads(kept[f"{arm}_looks"], kept[f"{arm}_orders"])
            row = (first[:, 0], first[:, LONG], put[:, EARLY], put[:, LATE])
            lines.append(f"{arm:8}" + "".join(f"{x.mean():12.1f}" for x in row))
    lines.append("4 hours   hour   left   new   full")
    for arm, (rounds, _) in ARMS.items():
        if rounds == FOUR:
            first, put = leads(kept[f"{arm}_looks"], kept[f"{arm}_orders"])
            for h in range(4):
                now = range(HOUR * h, min(HOUR * (h + 1), rounds))
                new = [i for i in now if i % EVERY]
                half = [i for i in now if i and i % EVERY in (0, 5, 6, 7, 8)]
                full_now = kept[f"{arm}_counts"][:, now[-1], 0].mean()
                row = f"{first[:, half].mean():7.1f}{put[:, new].mean():7.1f}{full_now:7.1%}"
                lines.append(f"{arm:10}{h + 1:4}{row}")
    return "\n".join(lines)


def run(arm: str, wirings: int, cache: str, workers: int):
    rounds, how = ARMS[arm]
    Path(cache).mkdir(parents=True, exist_ok=True)
    with Pool(workers) as pool:
        found = full.find(pool, range(FIRST, LAST), workers, wirings)
        orders = [taught(t, found[t][0], rounds) for t in found]
        jobs = [(cache, (SEED, t, *found[t], o, how)) for t, o in zip(found, orders, strict=True)]
        lives = pool.map(returns.life, jobs, chunksize=1)
    return np.array([life[0] for life in lives]), np.array(orders)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", choices=ARMS)
    parser.add_argument("--wirings", type=int, default=WIRINGS)
    parser.add_argument("--cache", default=".cache/tries8")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    kept = np.load(KEPT)
    if not args.run:
        print(tables(kept))
        return
    looks, orders = run(args.run, args.wirings, args.cache, args.workers)
    n = args.wirings
    assert np.array_equal(orders, kept[f"{args.run}_orders"][:n]), "the orders differ"
    assert np.array_equal(looks, kept[f"{args.run}_looks"][:n]), "the looks differ"
    print(f"{args.run}: {n} wirings, the same as the kept ones")


if __name__ == "__main__":
    main()
