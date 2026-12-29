"""Experiment 2: can both memories stay while the rule that holds now is recalled first?

    python research/rule-reversal/code/exp2.py --out OUT --part long --seeds 3300 3324
    python research/rule-reversal/code/exp2.py --out OUT --check      # recompute from raw

The lives of experiment 1. ``odd``: this share of the touches follows the other rule.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from run import TRIES, main, seconds
from turn import GAP, GROUPS, Turning, Way, lead, stimuli, told_apart

ARMS = {
    "own": Way(),
    "doubt": Way(doubt=0.3),
    "late": Way(hold="late", each=0.3),
    "quiet": Way(hold="quiet", each=0.3),
    "hasty": Way(hold="late", each=1.0),
}


@dataclass(frozen=True)
class Plan:
    phases: tuple[tuple[str, int], ...]  # X = old rests, Y = new ones, - = nothing; rounds
    tests: tuple[int, ...]  # after how many rounds of a phase memory is read (its end too)
    arms: tuple[str, ...]
    odd: float = 0.0


LONG = (("X", 160), ("Y", 160), ("X", 160))
PLANS = {
    "long": Plan(LONG, (0, 1, 2, 3, 8, 32), ("own", "doubt", "late", "quiet")),
    "odd": Plan(LONG, (0, 1, 2, 3, 8, 32, 64, 96, 128), ("own", "doubt", "late", "hasty"), 0.2),
    # how long being held lasts with nothing coming: the third phase is empty
    "rest": Plan((*LONG[:2], ("-", 160)), (0, 16, 32, 48, 64, 96, 128), ("own", "late", "quiet")),
}  # fmt: skip


def live(seed: int, name: str, plan: Plan, topology: int) -> dict[str, Any]:
    way, pairs = ARMS[name], stimuli(seed)
    rng = np.random.default_rng([seed, 22])
    rounds = sum(n for _, n in plan.phases)
    order = [rng.permutation(3).tolist() for _ in range(rounds)]
    waits = rng.integers(900, 1500, (rounds, 3))
    odd = np.random.default_rng([seed, 23]).random((rounds, 3)) < plan.odd
    total = 3000 + int(waits.sum()) + rounds * 3 * (GAP + 2)
    life = Turning(seed, way, total, topology)
    tests: list[dict[str, Any]] = []

    def test(phase: int, seen: int) -> None:
        cues = [p[0] for p in pairs[:3]]
        got = {"hits": life.read(cues, TRIES, seed + 10**6)}
        if way.hold:
            got["lifted"] = life.read(cues, TRIES, seed + 10**6, lift=True)
        counts = {k: np.rint(v * TRIES).astype(int).tolist() for k, v in got.items()}
        now = {"t": life.g.t, "alive": len(life.at), "born": len(life.sparks)}
        tests.append({"phase": phase, "rounds": seen, **now, **counts})

    life.run(3000)
    k = 0
    for phase, (kind, n) in enumerate(plan.phases):
        for seen in range(n):
            if seen in plan.tests:
                test(phase, seen)
            for i, wait in zip(order[k], waits[k].tolist(), strict=True):
                if kind == "-":
                    life.run(GAP + 2)
                else:
                    which = "XY"[int((kind == "Y") != odd[k, i])]
                    cue, rest = pairs[i + 3 * (which == "Y")]
                    life.touch(cue, f"{which}{i}:cue")
                    life.run(GAP - 2)
                    life.touch(rest, f"{which}{i}")
                life.run(wait)
            k += 1
        test(phase, n)
    kinds = [kind for kind, _ in plan.phases]
    return {
        "topology": topology,
        "holds": [k if k != "-" else kinds[i - 1] for i, k in enumerate(kinds)],
        "pairs": pairs,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where)} for a in arms]


def _seen(key: str) -> int:
    return int(key.split("_")[-1])


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """old_2_8 = the old rests, read in phase 2 after 8 rounds. first_: 1 = the rest that holds
    in this phase (an empty one: the last that held) is what comes, more than the other, by
    the time it is due; 0 = the other. more_: the same over the whole reading."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    q: dict[str, float] = {}
    holds = row["holds"]
    for t in row["tests"]:
        at = f"{t['phase'] + 1}_{t['rounds']}"
        for key, tail in (("hits", ""), ("lifted", "_lifted")):
            if key not in t:
                continue
            hits = np.array(t[key], float) / TRIES
            hits = np.concatenate([hits, hits])  # rows 3-5 have the cues of rows 0-2
            both = hits.sum(2)
            q[f"old{tail}_{at}"] = told_apart(both, pairs, GROUPS[0])
            q[f"new{tail}_{at}"] = told_apart(both, pairs, GROUPS[1])
            if not tail:
                now, was = GROUPS if holds[t["phase"]] == "X" else GROUPS[::-1]
                q[f"first_{at}"] = lead(hits[:, :, 0], pairs, now, was)
                q[f"more_{at}"] = lead(both, pairs, now, was)
        q[f"alive_{at}"], q[f"born_{at}"] = t["alive"], t["born"]
    ends = ("2_160", "3_160")
    if holds[2] == "X" and "first_3_3" in q:
        kept = min(q[f"{k}_{e}"] for k in ("old", "new") for e in ends)
        first = [q[f"first_{e}"] for e in ends]
        q["does_both"] = float(kept >= 0.75 and min(first) > 0.5)
        q["first_ends"] = float(np.mean(first))
        # the memory of the rule that does not hold, at the end of phases 2 and 3
        q["other_ends"] = (q["old_2_160"] + q["new_3_160"]) / 2
        steady = [v for k, v in q.items() if k[:6] == "first_" and k[6] in "23" and _seen(k) >= 8]
        q["first_steady"] = float(np.mean(steady))  # from 8 rounds after each change on
        q["first_soon"] = (q["first_2_3"] + q["first_3_3"]) / 2
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp2")
