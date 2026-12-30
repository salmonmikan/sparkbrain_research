"""Experiment 6: fewer ears than scenes. Does an ear nobody needs any more take the new scene?

    python research/context-in-field/code/seats.py --out OUT --seeds 8000 8024
    python research/context-in-field/code/seats.py --out OUT --check      # recompute from raw

160 visits to scenes 0, 1 and 2, drawn anew every time; then scene 0 never comes again and scene
3 does: 160 visits to 1, 2 and 3. Everything else is as in experiment 5 (handed.py). Its ears
close to every door that is not their scene's and stay so for good. ``Loose``: what an ear has
closed opens again little by little (``slack``), and every time the ear hears its scene it closes
anew. What it keeps open for its own scene is left alone, so an ear that has only not been called
still knows its scene, until another takes it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
import uneven
from exp1 import TRIES
from exp2 import Told
from exp5 import reading  # research/rule-reversal/code
from handed import LatePool, heard_by
from pool import Pool
from ring import Spark
from run import seconds
from scene import GAP, TAP, stimuli
from uneven import LateLone

NEAR = 14  # as in rule-reversal's exp3.py: only to leave room for the same number of ms
EVERY = 1000  # ms between two small openings


@dataclass(frozen=True)
class Loose(Pool):
    late: float = 0.5  # with 1 ms the last of eight ears heard a touch after the hush had passed
    hush: float = -6.0  # an open ear must stay quiet until the last of a touch has reached it
    slack: float = 0.0  # s: what is closed opens but for 1 / e of it in this time (0: never)
    slow: float = 9.0  # ms: a touch it does not know reaches an ear this much later (spread + 3)


class Seats(LatePool):
    """Every ear hears each door twice: at once (``w``, only what it has learned: its own scene, or
    against any other) and a little later (``v``, open to everything until the ear closes)."""

    shape: Loose

    def __init__(self, seed: int, shape: Loose, total_ms: int, topology: int) -> None:
        super().__init__(seed, shape, total_ms, topology)
        self.opened, none = 0, np.empty(0, int)
        self.slow = [self.new([d], [2.0 * self.birth.threshold], [1.0], ([], [], []), 1.0)
                     for d in self.doors]  # fmt: skip
        self.slows = {u: Spark(u, 0, none, none, none, "slow door") for u in self.slow}
        self.v = {ear: np.full(16, shape.open) for ear in self.ears}
        for ear in self.ears:
            self.w[ear][:] = 0.0
            self.write(ear)

    def beside(self) -> dict[int, Spark]:
        return super().beside() | getattr(self, "slows", {})

    def write(self, ear: int) -> None:
        s, thr = self.shape, self.birth.threshold
        late = 3.0 + s.late * list(self.ears).index(ear)
        for door, slow, w, v in zip(self.doors, self.slow, self.w[ear].tolist(),
                                    self.v[ear].tolist(), strict=True):  # fmt: skip
            self.link(door, ear, w * thr, late)
            self.link(slow, ear, v * thr, late + s.slow - 1.0)

    def learn(self, ear: int, t: float) -> None:
        n, s = len(self.learned), self.shape
        super().learn(ear, t)
        if len(self.learned) > n:
            on = np.isin(np.arange(16), self.learned[-1][2])
            self.v[ear] += s.step * (np.where(on, s.open, 0.0) - self.v[ear])
            self.write(ear)

    def run(self, ms: int) -> None:
        super().run(ms)
        s, gone = self.shape, self.g.t - self.opened
        if not s.slack or gone < EVERY:
            return
        self.opened, part = self.g.t, 1.0 - np.exp(-gone / 1000.0 / s.slack)
        for ear, w in self.w.items():
            w[w < 0] *= 1.0 - part
            self.v[ear] += part * (s.open - self.v[ear])
            self.write(ear)


ARMS = {
    "yields": exp1.Arm(Loose(many=3, slack=180.0)),
    "stays": exp1.Arm(Loose(many=3)),  # an ear once taken is taken for good
    "unasked": exp1.Arm(Loose(many=3, slack=180.0)),  # as ``yields``, but scene 3 never comes
    "spare": exp1.Arm(Loose(many=8)),  # taken for good, but there are ears nobody has taken
    "doors": uneven.ARMS["doors"],  # an ear is made for every scene
    "ring_told": exp1.Arm(Told()),
}


@dataclass(frozen=True)
class Plan:
    first: int  # visits to scenes 0, 1 and 2
    then: int  # visits to scenes 1, 2 and 3 (``unasked``: to 1 and 2)
    arms: tuple[str, ...]


PLANS = {"seats": Plan(160, 160, tuple(ARMS))}


def live(seed: int, name: str, plan: Plan) -> dict[str, Any]:
    shape, (pairs, scenes) = ARMS[name].shape, stimuli(seed, 4, True)
    rng = np.random.default_rng([seed, 62])
    last = 3 if name == "unasked" else 4
    where = [*rng.integers(0, 3, plan.first).tolist(), *rng.integers(1, last, plan.then).tolist()]
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (len(where), 7))
    total = 3000 + int(wait.sum()) + len(where) * (3 * TAP + 6 * (NEAR + GAP + 2))
    cls = Seats if isinstance(shape, Loose) else LateLone
    life: Any = cls(seed, shape, total, seed)
    told, cues = getattr(shape, "told", False), [p[0] for p in pairs[:3]]
    tests: list[dict[str, Any]] = []
    stood: list[int] = []

    def ring_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        return next((r for r, s in life.marks.items() if set(s.source.tolist()) == source), -2)

    def tell(scene: int) -> None:
        if told and ring_of(scene) in life.marks:
            life.change(ring_of(scene))

    def test(seen: int) -> None:
        hits, right, here = [], [], life.stands
        for s, places in enumerate(scenes):
            tell(s)
            h, at = life.ask(places, cues, (1000,), TRIES, seed + 10**6, 3)
            hits.append(np.rint(h[0] * TRIES).astype(int).tolist())
            right.append(int((at[0] == ring_of(s)).sum()))
        if told and here in life.marks:
            life.change(here)
        tests.append({"visits": seen, "alive": len(life.at), "right": right, "hits": hits})

    life.run(3000)
    for v, s in enumerate(where):
        if v == plan.first:
            test(v)
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            life.touch(scenes[s], f"scene{s}")
        tell(s)
        life.run(int(wait[v, 0]))
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            stood.append(int(life.stands == ring_of(s)))
            cue, rest = pairs[i + 3 * s]
            life.touch(cue, f"{'XYZW'[s]}{i}:cue")
            life.run(GAP - 2)
            life.touch(rest, f"{'XYZW'[s]}{i}")
            life.run(int(wait[v, k + 1]))
    test(len(where))
    row = {
        "pairs": pairs,
        "scenes": scenes,
        "where": where,
        "first_part": plan.first,
        "stood": stood,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "heard_by": heard_by(life, scenes),
        "hz": seconds(life.rate),
    }
    if isinstance(life, Seats):
        place = {int(u): p for p, u in enumerate(life.row)}
        row["ears"] = [sorted(place[u] for u in e.source.tolist()) for e in life.ears.values()]
        order_of = list(life.ears)
        row["learned"] = [[round(t), order_of.index(e), on] for t, e, on in life.learned]
    return row


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part])} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    """At the end, right after a scene is touched: how often does its own rest come first?
    new_first: scene 3, kept_first: scenes 1 and 2, gone_first: scene 0, which has not come for 160
    visits; half_first: scenes 0 to 2 before that. still_known: does an ear stand for scene 0 at the
    end? new_heard, kept_heard: share of the last 80
    visits to scene 3 (to 1 and 2) with its ring, and no other, going at every cue. gave_way: did
    the ear that had scene 0 take scene 3? alive: units at the end."""
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    half, end = [[reading(np.array(h, float) / TRIES, pairs, s)[0]
                  for s, h in enumerate(t["hits"])] for t in row["tests"]]  # fmt: skip
    q = {"half_first": float(np.mean(half[:3])), "new_first": end[3],
         "kept_first": (end[1] + end[2]) / 2, "gone_first": end[0]}  # fmt: skip
    ok = np.array(row["stood"]).reshape(len(row["where"]), -1).min(1)[-80:]
    late = np.array(row["where"])[-80:]
    if (late == 3).any():
        q["new_heard"] = float(ok[late == 3].mean())
    q["kept_heard"] = float(ok[late != 3].mean())
    q["alive"] = float(row["tests"][-1]["alive"])
    q["max_hz"] = max(row["hz"])
    if "ears" in row:
        ears, key = row["ears"], [sorted(s) for s in row["scenes"]]
        had = {}
        for _, e, on in row["learned"]:
            had.setdefault(e, []).append(on)
        q["gave_way"] = float(any(key[0] in had.get(e, []) for e, x in enumerate(ears)
                                  if x == key[3]))  # fmt: skip
        q["still_known"] = float(key[0] in ears)
        there = key[1 : 1 + len(set(late.tolist()))]
        q["one_each"] = float(np.mean([ears.count(k) == 1 for k in there]))
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "seats", (8000, 8024))
