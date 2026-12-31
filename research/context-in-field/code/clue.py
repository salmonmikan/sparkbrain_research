"""Experiment 9: a scene comes unannounced. Can the field tell where it is from what happens?

    python research/context-in-field/code/clue.py --out OUT --seeds 8600 8624
    python research/context-in-field/code/clue.py --out OUT --check      # recompute from raw

The life of experiment 5 (eight ears for four scenes), but in the second part the touch that says
which scene it is is left out of half of the visits. New in the field (``Clued``):

witness  born with the first pair of touches of its kind; fires when this cue and then this rest
         are touched, in whatever scene; any other place holds it back;
memo     one for every witness; its witness starts it and it keeps itself firing, as a ring does.
         Its cue stops it, and so does any nod. So the memos that are going say what followed
         each cue the last time, since the scene was last turned;
hint     one beside every nod; listens to the memos, and makes its nod fire when they fit its
         scene, which turns the scene as if it had been heard. Its own ring keeps it quiet.

A memo's link to a hint moves whenever the memo's cue has come while that hint's ring is going:
up if the witness then fired (this scene has this pair), down if it did not; but not while the
memos, taken together, already speak against that scene (``wary``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
from exp1 import TRIES, count
from exp2 import Told
from exp5 import reading  # research/rule-reversal/code
from ring import LOOP, Spark, grow
from run import seconds
from scene import GAP, TAP, stimuli
from seats import NEAR, Loose, Seats
from uneven import LateLone

grow.SPARE_LINKS = 4 * 4096  # the memos have many links: room for them, nothing else changes


@dataclass(frozen=True)
class Clues(Loose):
    many: int = 8
    clue: bool = True
    yes: float = 0.6  # a memo's link to the hint of a scene that has its pair, times threshold
    no: float = -1.5  # ... of a scene in which its cue is followed by something else
    pace: float = 0.1
    sums: float = 20.0  # ms a push lasts in a hint: one round of a memo
    cut: float = 1.5  # how strongly a memo's own cue stops it (its places share this)
    wary: bool = True  # nothing moves while what the memos say speaks against that ring


class Clued(Seats):
    shape: Clues

    def __init__(self, seed: int, shape: Clues, total_ms: int, topology: int) -> None:
        self.witness: dict[int, tuple[Spark, tuple[int, ...], tuple[int, ...]]] = {}
        self.memos: dict[int, Spark] = {}  # witness -> its memo
        self.hints: dict[int, Spark] = {}  # ear -> its hint
        super().__init__(seed, shape, total_ms, topology)
        self.says: dict[int, dict[int, float]] = {}  # witness -> ear -> weight
        if not shape.clue:
            return
        none, thr = np.empty(0, int), self.birth.threshold
        for ear, nod in self.nods.items():
            ring = next(r for r, e in self.ear_of.items() if e == ear)
            unit = self.new([ring], [-3.0], [1.0], ([nod.unit], [2.0 * thr], [1.0]), shape.sums)
            self.hints[ear] = Spark(unit, 0, none, none, none, "hint")

    def beside(self) -> dict[int, Spark]:
        more = {w.unit: w for w, _, _ in self.witness.values()}
        more |= {x.unit: x for x in (*self.memos.values(), *self.hints.values())}
        return super().beside() | more

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        now = self.g.t
        went = self.going()
        ev = super().touch(places, label)
        if not self.shape.clue:
            return ev
        doors = list(self.doors.values())
        came = tuple(p for p, d in enumerate(doors) if any(x >= now for x in d.fired[-3:]))
        cue = tuple(p for p, d in enumerate(doors)
                    if any(now - 42 <= x <= now - 10 for x in d.fired[-3:]))  # fmt: skip
        if len(cue) < 2 or len(came) < 2:
            return ev
        if not any((c, r) == (cue, came) for _, c, r in self.witness.values()):
            self.see(cue, came)
        self.weigh(cue, came, went)
        return ev

    def see(self, cue: tuple[int, ...], rest: tuple[int, ...]) -> None:
        doors, thr, none = list(self.doors), self.birth.threshold, np.empty(0, int)
        n, m = len(cue), len(rest)
        others = [d for p, d in enumerate(doors) if p not in cue and p not in rest]
        unit = self.new([*[doors[p] for p in (*cue, *rest)], *others],
                        [*[1.3 * thr / n] * n, *[1.3 * thr / m] * m, *[-1.2 * thr] * len(others)],
                        [*[3.0 + GAP] * n, *[3.0] * m, *[2.0] * len(others)], ([], [], []),
                        4.0)  # fmt: skip
        self.witness[unit] = (Spark(unit, self.g.t, none, none, none, "witness"), cue, rest)
        b, after = self.shape, np.arange(1.0, LOOP, 2.0)
        k, nods = len(after), [x.unit for x in self.nods.values()]
        memo = self.new([*np.repeat([doors[p] for p in cue], k).tolist(),
                         *np.repeat(nods, k).tolist(), unit],
                        [*[-b.cut / n] * (n * k), *[b.stop] * (len(nods) * k), b.start],
                        [*np.tile(after, n + len(nods)).tolist(), 3.0], ([], [], []),
                        b.fade)  # fmt: skip
        self.link(memo, memo, b.loop, float(LOOP))
        self.memos[unit] = Spark(memo, self.g.t, none, none, none, "memo")
        self.says[unit] = dict.fromkeys(self.hints, 0.0)

    def weigh(self, cue: tuple[int, ...], rest: tuple[int, ...], went: list[int]) -> None:
        s, thr = self.shape, self.birth.threshold
        if len(went) != 1:
            return
        ear, late = self.ear_of[went[0]], self.g.t - LOOP - 2
        told = [w[ear] for u, w in self.says.items() if self.witness[u][1:] == (cue, rest)
                or (self.witness[u][1] != cue and self.memos[u].fired[-1:] > [late])]  # fmt: skip
        if s.wary and sum(told) < 0:
            return
        for unit, (_, c, r) in self.witness.items():
            if c != cue:
                continue
            w = self.says[unit]
            w[ear] += s.pace * ((s.yes if r == rest else s.no) - w[ear])
            self.link(self.memos[unit].unit, self.hints[ear].unit, w[ear] * thr, 1.0)


ARMS = {
    "clue": exp1.Arm(Clues()),
    "deaf": exp1.Arm(Clues(clue=False)),
    "rash": exp1.Arm(Clues(wary=False)),
    "ring_told": exp1.Arm(Told()),
}


@dataclass(frozen=True)
class Plan:
    said: int  # visits that all begin with the touch of their scene
    half: int  # visits of which half do
    arms: tuple[str, ...]


PLANS = {"clue": Plan(120, 120, tuple(ARMS))}


def now(life: Any, cues: list[Any], seed: int) -> list[Any]:
    """On frozen copies: each cue at this very moment, no scene touched."""
    out = np.zeros((len(cues), 16, 2), int)
    for k in range(TRIES):
        noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
        for i, cue in enumerate(cues):
            out[i] += count(life.g.frozen(noise, 40), cue)
    return out.tolist()


def live(seed: int, name: str, plan: Plan) -> dict[str, Any]:
    shape, (pairs, scenes) = ARMS[name].shape, stimuli(seed, 4, True)
    rng = np.random.default_rng([seed, 92])
    n = plan.said + plan.half
    where = rng.integers(0, 4, n).tolist()
    said = [True] * plan.said + (rng.random(plan.half) < 0.5).tolist()
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (n, 7))
    total = 3000 + int(wait.sum()) + n * (3 * TAP + 6 * (NEAR + GAP + 2))
    told = getattr(shape, "told", False)
    life: Any = (LateLone if told else Clued)(seed, shape, total, seed)
    cues = [p[0] for p in pairs[:3]]
    stood: list[list[int]] = []
    reads: list[dict[str, Any]] = []
    tests: list[dict[str, Any]] = []

    def ring_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        return next((r for r, s in life.marks.items() if set(s.source.tolist()) == source), -2)

    def tell(scene: int) -> None:
        if told and ring_of(scene) in life.marks:
            life.change(ring_of(scene))

    def test(seen: int) -> None:
        hits, here = [], life.stands
        for s, places in enumerate(scenes):
            tell(s)
            h, _ = life.ask(places, cues, (1000,), TRIES, seed + 10**6, 3)
            hits.append(np.rint(h[0] * TRIES).astype(int).tolist())
        if told and here in life.marks:
            life.change(here)
        tests.append({"visits": seen, "alive": len(life.at), "hits": hits})

    life.run(3000)
    for v, s in enumerate(where):
        if v == plan.said:
            test(v)
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            if said[v]:
                life.touch(scenes[s], f"scene{s}")
            else:
                life.run(2)
        tell(s)
        life.run(int(wait[v, 0]))
        stood.append([])
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            stood[-1].append(next((c for c in range(4) if life.stands == ring_of(c)), -1))
            if k in (0, 3, 5) and v >= plan.said:
                reads.append({"v": v, "k": k, "hits": now(life, cues, seed + 10**6)})
            cue, rest = pairs[i + 3 * s]
            life.touch(cue, f"{'XYZW'[s]}{i}:cue")
            life.run(GAP - 2)
            life.touch(rest, f"{'XYZW'[s]}{i}")
            life.run(int(wait[v, k + 1]))
    test(n)
    row = {
        "pairs": pairs,
        "scenes": scenes,
        "where": where,
        "said": [int(x) for x in said],
        "order": order,
        "first_part": plan.said,
        "stood": stood,
        "reads": reads,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "hz": seconds(life.rate),
    }
    if getattr(life, "witness", None):
        ears = {e: next((c for c in range(4) if life.ear_of.get(ring_of(c)) == e), -1)
                for e in life.hints}  # fmt: skip
        row["witness"] = [[c, r, {ears[e]: round(x, 3) for e, x in life.says[u].items()}]
                          for u, (_, c, r) in life.witness.items()]  # fmt: skip
        row["hinted"] = [[ears[e], round(t)] for e, h in life.hints.items() for t in h.fired]
    return row


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part])} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """Second part only. A visit is ``dark`` if its scene was not touched and it is not the scene
    of the visit before. dark_k: at cue k (0 to 5) of a dark visit, is the right ring (and no
    other) going? first_k (k = 0, 3, 5): how often does the right rest come first then?
    lit_*: the same for visits whose scene was touched. end, half: every scene touched and read
    on a frozen copy, as in the experiments before."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    where, said, start = row["where"], row["said"], row["first_part"]
    kind = {v: "lit" if said[v] else "dark" if where[v] != where[v - 1] else "same"
            for v in range(start, len(where))}  # fmt: skip
    q: dict[str, float] = {}
    for name in ("lit", "dark", "same"):
        at = [v for v, x in kind.items() if x == name]
        for k in range(6):
            q[f"{name}_{k}"] = float(np.mean([row["stood"][v][k] == where[v] for v in at]))
        for k in (0, 3, 5):
            got = [reading(np.array(r["hits"], float) / TRIES, pairs, where[r["v"]])[0]
                   for r in row["reads"] if r["k"] == k and kind[r["v"]] == name]  # fmt: skip
            q[f"{name}_first_{k}"] = float(np.mean(got))
    for name, t in zip(("half", "end"), row["tests"], strict=True):
        q[name] = float(np.mean([reading(np.array(h, float) / TRIES, pairs, s)[0]
                                 for s, h in enumerate(t["hits"])]))  # fmt: skip
        q[f"alive_{name}"] = float(t["alive"])
    q["max_hz"] = max(row["hz"])
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "clue", (8600, 8624))
