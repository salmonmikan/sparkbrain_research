"""Looks at the teaching itself behind small tries 4-6: counts only, no arms to compare, no lines.

grown: where the connections that grew go (within one way, across the two ways).
when: how many fields the rule of ``alone.strangers`` takes for rivals, stimulus by stimulus.
same: how alike in time two small fields fire after a stimulus.
found: of the pairs taken for rivals once the teaching is over, how many are of the same step in the
two ways, of the two ways at all, next places, and how many of these a lot draws (small try 7).

    python look.py grown|when|same|found --from research/memory-to-memory/results/exp3/topology16321
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import alone
import base
import chain
import numpy as np
import order
import pools

I = chain.NAMES.index  # noqa: E741
STEP_MS, LOOK_MS = 10, 150


def teach(seed: int, topology: int, at: Any, pair: str, arm: str, watch: Any = None) -> Any:
    taught = [base.stroke(x, at) for x in chain.lessons("turns", pair, seed)]
    return pools.teach(seed, topology, taught, alone.share_out(arm, at, 0, pair), watch)


def steps(pair: str) -> list[tuple[int, int]]:
    return [(I(a), I(b)) for way in chain.ways(pair) for a, b in zip(way, way[1:], strict=False)]


def across(pair: str) -> list[tuple[int, int]]:
    one, two = chain.ways(pair)
    return [(I(a), I(b)) for a in one for b in two]


def grown(topology: int, at: Any) -> None:
    place = np.tile(alone.columns(at), 8)
    for arm in ("one", "weak", "foe4"):
        rows = []
        for pair in "XY":
            for seed in (9930, 9932):
                _, new = teach(seed, topology, at, pair, arm)
                grew = np.zeros((8, 8))
                ends = (place[new[:, 0].astype(int)], place[new[:, 1].astype(int)])
                np.add.at(grew, ends, new[:, 2])
                other = sum(grew[a, b] + grew[b, a] for a, b in across(pair))
                rows.append((grew.sum(), sum(grew[a, b] for a, b in steps(pair)), other))
        print(arm, "all {:.1f}, to the next place {:.1f}, across {:.1f}".format(*np.mean(rows, 0)))


def when(topology: int, at: Any) -> None:
    for arm in ("weak", "self4"):
        mine = alone.share_out("weak", at, 0)
        act = alone.rivals(arm, mine, alone.columns(at), 9930)
        seen: list[tuple[int, int]] = []

        def watch(new: np.ndarray, act: Any = act, seen: Any = seen) -> None:
            pairs = alone.strangers(new, alone.columns(at))
            seen.append(tuple(sum(pairs[x] for x in xs) for xs in (across("X"), steps("X"))))
            if act:
                act(new)

        taught = [base.stroke(x, at) for x in chain.lessons("turns", "X", 9930)]
        pools.teach(9930, topology, taught, mine, watch)
        for k in (4, 12, 24, 40, 60, len(seen) - 1):
            print(f"{arm} after {k}: {seen[k][0]} of 16 across, {seen[k][1]} of 6 next places")


def same(topology: int, at: Any) -> None:
    """The run is cut into steps, which changes nothing in it (same weights to the last bit)."""
    place, whole = np.tile(alone.columns(at), 8), order.FastLive.run
    bins: list[np.ndarray] = []

    def run(live: Any, ms: int) -> np.ndarray:
        every, trace = np.zeros(live.n), []
        for k in range(0, ms, STEP_MS):
            trace.append(whole(live, min(STEP_MS, ms - k)))
            every += live.counts
            if ms == order.EVERY_MS and k < LOOK_MS:
                bins.append(np.bincount(place, live.counts, 8))
        live.counts = every
        return np.concatenate(trace)

    plain = teach(9930, topology, at, "X", "weak")
    order.FastLive.run = run
    try:
        cut = teach(9930, topology, at, "X", "weak")
    finally:
        order.FastLive.run = whole
    alike = np.corrcoef(np.array(bins).T)
    print("the same run:", plain[0] == cut[0])
    print("rivals", np.round([alike[k, k + 4] for k in range(4)], 2))
    print("next places", np.round([alike[x] for x in steps("X")], 2))


def found(topology: int, at: Any) -> None:
    rows = []
    for pair in "XY":
        for seed in (9900, 9905, 9910, 9915):
            pairs = alone.strangers(teach(seed, topology, at, pair, "weak")[1], alone.columns(at))
            for lot in (False, True):
                p = alone.dealt_anew(pairs, seed) if lot else pairs
                one, two = ([I(x) for x in way] for way in chain.ways(pair))
                same_step = sum(p[a, b] for a, b in zip(one, two, strict=True))
                ways = [sum(p[x] for x in xs) for xs in (across(pair), steps(pair))]
                rows.append((lot, p.sum() / 2, same_step, *ways))
    x = np.array(rows, float)
    for lot, name in enumerate(("found", "by lot")):
        m = x[x[:, 0] == lot].mean(0)[1:]
        print(topology, name, "pairs {:.1f} of 28, same step {:.1f} of 4,".format(*m), end=" ")
        print("across {:.1f} of 16, next places {:.1f} of 6".format(*m[2:]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("what", choices=["grown", "when", "same", "found"])
    ap.add_argument("--from", dest="source", type=Path, required=True)
    args = ap.parse_args()
    known = json.loads((args.source / "summary.json").read_text())
    topology = int(args.source.name.removeprefix("topology"))
    globals()[args.what](topology, known["at"])
