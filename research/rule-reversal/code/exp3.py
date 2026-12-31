"""Experiment 3: two rules hold in two scenes. Is the right one recalled first before a miss?

    python research/rule-reversal/code/exp3.py --out OUT --part mixed --seeds 3600 3624
    python research/rule-reversal/code/exp3.py --out OUT --check      # recompute from raw

A life: 3 s alone, then visits. A visit is to scene 0 or 1, drawn anew every time (``back``: ten
minutes to one, ten to the other, ten to the first again). The scene is touched three times
(``once``: once), about a second goes by, then each cue comes twice, followed by its rest of
that scene. ``near``: the scene is touched just before every single cue instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
from run import TRIES, main, seconds
from scene import GAP, TAP, Placed, Scenes, stimuli, unheard
from turn import GROUPS, lead, told_apart

AWAY = 80  # visits, about 12 minutes
NEAR = 14  # ms from the scene to the cue: within reach of the rule that joins touches


@dataclass(frozen=True)
class Arm:
    way: Placed = field(default_factory=Placed)
    taps: int = 3  # how often the scene is touched at the start of a visit
    near: bool = False
    blind: bool = False  # the scene that is touched has nothing to do with the rule


# what was right many times in a scene is not given up after being wrong twice there
KNOWS = Placed(hold="late", each=0.3, ends=(-1.0, 2.0), scenes=True)
ARMS = {
    "own": Arm(),
    "late": Arm(Placed(hold="late", each=0.3)),
    "scene": Arm(KNOWS),
    "older": Arm(replace(KNOWS, older=True)),  # not in the plan: run after the review of #269
    "blind": Arm(KNOWS, blind=True),
    "once": Arm(replace(KNOWS, sure=False), taps=1),
    "near": Arm(taps=1, near=True),
}


@dataclass(frozen=True)
class Plan:
    visits: int
    blocks: int  # 0: every visit's scene is drawn anew; else this many visits to each in turn
    rounds: int
    tests: tuple[int, ...]  # after how many visits memory is read (the end too)
    arms: tuple[str, ...]
    gaps: tuple[int, ...] = (1000,)  # ms from the scene to the cue in a reading
    more: tuple[int, ...] = (100, 1000, 10000, 60000)  # at the end, for ``scene``
    swap: int = 0  # from this visit on, each scene has the rests of the other (0: never)
    learn: int = 0  # after that many visits to all scenes scene 0 stays away, then scene 1 (AWAY)
    scenes: int = 2
    drawn: int = 2  # that many are drawn, the first ``scenes`` of them are used
    alike: bool = False  # scene.py: scenes that agree on some cues
    odd: float = 0.0  # this share of the cues is followed by the rest it has in another scene
    turns: int = 0  # from this visit, one to scene 0, on it has the other rest of every cue
    after: tuple[int, ...] = ()  # read again after so many visits to scene 0 from ``turns`` on
    gone: int = 0  # scene 0 stays away for so many visits before ``turns``
    flips: int = 1  # from ``turns`` on the rests of scene 0 change that many times, there and back
    flip: int = 0  # after so many visits to it each time
    fresh: bool = False  # scene 0 changes to rests that no scene ever had (scene.py: unheard)


PLANS = {
    "mixed": Plan(160, 0, 2, (2, 4, 8, 16, 32, 80),
                  ("own", "late", "scene", "blind", "once", "near")),
    # ten minutes in one scene, ten in the other, and back
    "back": Plan(240, 80, 2, (80, 81, 82, 84, 160, 161, 162, 164), ("own", "late", "scene")),
}  # fmt: skip


def live(seed: int, name: str, plan: Plan, topology: int, arms: dict[str, Arm] = ARMS,
         kind: type[Scenes] = Scenes) -> dict[str, Any]:  # fmt: skip
    arm, (pairs, scenes) = arms[name], stimuli(seed, plan.drawn, plan.alike)
    pairs, scenes = pairs[: 3 * plan.scenes], scenes[: plan.scenes]
    if plan.fresh:  # one more row, of no scene
        pairs = [*pairs, *unheard(seed, pairs, scenes)]
    rng = np.random.default_rng([seed, 32])
    where = rng.integers(0, plan.scenes, plan.visits)
    if plan.blocks:
        where = np.arange(plan.visits) // plan.blocks % 2
    for away, start in enumerate(range(plan.learn, plan.visits, AWAY) if plan.learn else ()):
        others = [s for s in range(plan.scenes) if s != away]
        where[start : start + AWAY] = rng.choice(others, len(where[start : start + AWAY]))
    if plan.turns:
        where[plan.turns] = 0
        gone = np.random.default_rng([seed, 34]).integers(1, plan.scenes, plan.gone)
        where[plan.turns - plan.gone : plan.turns] = gone
    again = plan.turns + np.flatnonzero(where[plan.turns :] == 0) if plan.after else np.zeros(0)
    reads = {*plan.tests, *(int(again[n]) for n in plan.after)}  # before the visit after the n-th
    # visits in which scene 0 has the other rests
    other = np.arange(plan.visits) >= plan.turns if plan.turns else np.zeros(plan.visits, bool)
    if plan.flip:
        nth = np.cumsum(other & (where == 0)) - 1
        other &= np.minimum(nth // plan.flip, plan.flips - 1) % 2 == 0
    told = rng.integers(0, 2, plan.visits) if arm.blind else where
    order = [[rng.permutation(3).tolist() for _ in range(plan.rounds)] for _ in where]
    wait = rng.integers(900, 1500, (plan.visits, 1 + 3 * plan.rounds))
    odd = np.random.default_rng([seed, 33]).random((plan.visits, 3 * plan.rounds)) < plan.odd
    total = 3000 + int(wait.sum()) + plan.visits * (3 * TAP + 3 * plan.rounds * (NEAR + GAP + 2))
    life = kind(seed, arm.way, total, topology)
    cues = [p[0] for p in pairs[:3]]
    tests: list[dict[str, Any]] = []
    told_so = getattr(arm.way, "told", False)  # doubt.py: the program says where it is
    stood = []  # at each cue: does the scene that is there stand?
    picked: list[int] = []  # doubt.py: each time another scene was put up, was it that one?

    def unit_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        return next((u for u, s in life.marks.items() if set(s.source.tolist()) == source), -2)

    def tell(scene: int) -> None:
        if told_so and unit_of(scene) in life.marks:
            life.change(unit_of(scene))

    def test(seen: int, gaps: tuple[int, ...]) -> None:
        hits, right = [], []
        here = life.stands
        for s, places in enumerate(scenes):
            if not getattr(arm.way, "listens", False):  # weigh.py: in a reading it has to hear
                tell(s)
            h, at = life.ask(places, cues, gaps, TRIES, seed + 10**6, arm.taps)
            hits.append(np.rint(h * TRIES).astype(int))
            right.append((at == unit_of(s)).sum(1).tolist())
        if told_so and here is not None:
            life.change(here)
        for j, gap in enumerate(gaps):
            tests.append({"visits": seen, "gap": gap, "alive": len(life.at),
                          "born": len(life.sparks), "right": [r[j] for r in right],
                          "hits": [h[j].tolist() for h in hits]})  # fmt: skip

    normal = (NEAR,) if arm.near else plan.gaps
    life.run(3000)
    for v, s in enumerate(where.tolist()):
        if v in reads:
            test(v, normal)
        if not arm.near:
            for tap in range(arm.taps):
                life.run((TAP - 2) * (tap > 0))
                life.touch(scenes[told[v]], f"scene{told[v]}")
        tell(told[v])
        life.run(int(wait[v, 0]))
        k = 0
        rule = s ^ int(0 < plan.swap <= v)
        for cycle in order[v]:
            for i in cycle:
                if arm.near:
                    life.touch(scenes[s], f"scene{s}")
                    life.run(NEAR - 2)
                stood.append(int(life.stands == unit_of(told[v])))
                cue, rest = pairs[i + 3 * rule]
                now = rule
                # an exception, or changed: the next scene that has another rest for this cue
                # (an exception once it has changed: the old rest)
                if odd[v, k] != (other[v] and s == 0):
                    now = next(o for o in (*range(rule + 1, plan.scenes), *range(rule))
                               if pairs[i + 3 * o][1] != rest)  # fmt: skip
                    if plan.fresh and other[v]:
                        now = plan.scenes
                    rest = pairs[i + 3 * now][1]
                life.touch(cue, f"{'XYZWN'[now]}{i}:cue")
                life.run(GAP - 2)
                life.touch(rest, f"{'XYZWN'[now]}{i}")
                if len(getattr(life, "doubts", ())) > len(picked):
                    picked.append(int(life.stands == unit_of(told[v])))
                k += 1
                life.run(int(wait[v, k]))
    test(plan.visits, plan.more if name in ("scene", "older") and not plan.blocks else normal)
    return {
        "topology": topology,
        "pairs": pairs,
        "scenes": scenes,
        "where": where.tolist(),
        "stood": stood,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "marks": [[s.t, len(s.fired)] for s in life.marks.values()],
        "hz": seconds(life.rate),
        **({"doubts": life.doubts, "picked": picked} if hasattr(life, "doubts") else {}),
    }


def job(args: tuple[int, tuple[str, ...], str, int | None]) -> list[dict[str, Any]]:
    seed, arms, part, topology = args
    where = seed if topology is None else topology
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part], where)} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """first_80 = after 80 visits, right after the scene, before any cue came in it: how often
    is it the rest of this scene that comes, more than the other, by the time it is due? (1 =
    always, 0.5 = no telling.) here_ / other_: the memory of the rule that holds in the scene /
    in the other one. first0_ / first1_: in scene 0 / 1 alone. At the end of ``scene`` also by
    gap: first_end_60000."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    end = max(t["visits"] for t in row["tests"])
    q: dict[str, float] = {}
    for t in row["tests"]:
        first, here, other = [], [], []
        for s, counts in enumerate(t["hits"]):
            hits = np.array(counts, float) / TRIES
            hits = np.concatenate([hits, hits])  # rows 3-5 have the cues of rows 0-2
            now, was = GROUPS[s], GROUPS[1 - s]
            first.append(lead(hits[:, :, 0], pairs, now, was))
            here.append(told_apart(hits.sum(2), pairs, now))
            other.append(told_apart(hits.sum(2), pairs, was))
        got = {"first": np.mean(first), "here": np.mean(here), "other": np.mean(other),
               "right": np.mean(t["right"]) / TRIES,
               "both": min(here + other) >= 0.75,
               "does_all": min(here + other) >= 0.75 and min(first) > 0.5}  # fmt: skip
        names = [str(t["visits"]) if t["visits"] < end else f"end_{t['gap']}"]
        if t["visits"] == end and t["gap"] in (NEAR, 1000):
            names.append("end")
        for at in names:
            q |= {f"{k}_{at}": float(v) for k, v in got.items()}
            q |= {f"first{s}_{at}": float(v) for s, v in enumerate(first)}
            q[f"alive_{at}"] = t["alive"]
    q["stood"] = float(np.mean(row["stood"][len(row["stood"]) // 2 :]))
    q["hz"], q["max_hz"] = float(np.mean(row["hz"])), max(row["hz"])
    return q


if __name__ == "__main__":
    main(__doc__, ARMS, PLANS, job, quantities, "exp3")
