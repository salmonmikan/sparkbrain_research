"""Experiment 8: a scene comes back after its ear was given away. Is it learned faster than new?

    python research/context-in-field/code/savings.py --out OUT --seeds 8400 8424
    python research/context-in-field/code/savings.py --out OUT --check      # recompute from raw

Three ears, as in experiment 6 (seats.py). First scenes 0, 1 and 2 come by lot; then scene 0 stays
away and scene 3 comes in its place, and takes its ear; then scene 3 stays away and scene 0 comes.
``*_new``: the same life, touch for touch, but in the first part nothing at all happens whenever
scene 0 would have come: for this field scene 0 is new at the end.
At the very end scene 0 is read twice more on the same frozen field: without the Sparks born in
scene 3, and without those that scene 0 had left behind from the first part.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import exp1
import numpy as np
from exp1 import TRIES
from exp5 import reading  # research/rule-reversal/code
from run import seconds
from scene import GAP, TAP, stimuli
from seats import NEAR, Loose, Seats

READ = (0, 1, 2, 4, 8, 16, 24)  # after this many visits to scene 0 in the last part
EARLY = (1, 2, 4, 8)  # ``early``: their mean; ``late``: after 16 and at the very end
ARMS = {
    "back": exp1.Arm(Loose(many=3, slack=180.0)),
    "back_new": exp1.Arm(Loose(many=3, slack=180.0)),
    "kept": exp1.Arm(Loose(many=8)),  # taken for good and enough for all: no seat is ever lost
    "kept_new": exp1.Arm(Loose(many=8)),
}


class Mute(Seats):
    def ask_without(self, units: list[int], *given: Any) -> Any:
        """As ``ask``, but these units cannot fire."""
        self.g, was = self.g.frozen(0, 1), self.g
        try:
            for u in units:
                self.g.retune(u, 1e9, self.shape.fade, 1.0)
            return self.ask(*given)
        finally:
            self.g = was


@dataclass(frozen=True)
class Plan:
    parts: tuple[int, int, int]  # visits to scenes 0, 1, 2; to 1, 2, 3; to 0, 1, 2
    arms: tuple[str, ...]


PLANS = {"savings": Plan((120, 160, 100), tuple(ARMS))}


def live(seed: int, name: str, plan: Plan) -> dict[str, Any]:
    shape, (pairs, scenes) = ARMS[name].shape, stimuli(seed, 4, True)
    rng, new = np.random.default_rng([seed, 82]), name.endswith("_new")
    one, two, three = plan.parts
    where = [*rng.integers(0, 3, one).tolist(), *rng.integers(1, 4, two).tolist(),
             *rng.integers(0, 3, three).tolist()]  # fmt: skip
    order = [[rng.permutation(3).tolist() for _ in range(2)] for _ in where]
    wait = rng.integers(900, 1500, (len(where), 7))
    total = 3000 + int(wait.sum()) + len(where) * (3 * TAP + 6 * (NEAR + GAP + 2))
    life: Any = Mute(seed, shape, total, seed)
    cues = [p[0] for p in pairs[:3]]
    tests: list[dict[str, Any]] = []
    stood: list[int] = []
    old: list[int] = []  # units

    def ring_of(scene: int) -> int:
        source = set(life.row[list(scenes[scene])].tolist())
        return next((r for r, s in life.marks.items() if set(s.source.tolist()) == source), -2)

    def test(seen: int, which: tuple[int, ...]) -> None:
        hits, right = [], []
        for s in which:
            h, at = life.ask(scenes[s], cues, (1000,), TRIES, seed + 10**6, 3)
            hits.append(np.rint(h[0] * TRIES).astype(int).tolist())
            right.append(int((at[0] == ring_of(s)).sum()))
        tests.append({"seen": seen, "which": which, "alive": len(life.at), "right": right,
                      "rings": [ring_of(s) for s in range(4)], "hits": hits})  # fmt: skip

    def born_in(scene: int) -> list[int]:
        return [u for u, s in life.at.items() if s.label[0] == "XYZW"[scene]]

    life.run(3000)
    came = 0
    for v, s in enumerate(where):
        if v in (one, one + two):
            test(-1, (0, 1, 2, 3))
            old = born_in(0)
            left = sorted({life.at[u].label for u in old})
        if v >= one + two and s == 0:
            if came in READ:
                test(came, (0,))
            came += 1
        empty = new and v < one and s == 0
        for tap in range(3):
            life.run((TAP - 2) * (tap > 0))
            if empty:
                life.run(2)
            else:
                life.touch(scenes[s], f"scene{s}")
        life.run(int(wait[v, 0]))
        for k, i in enumerate(i for cycle in order[v] for i in cycle):
            stood.append(int(life.stands == ring_of(s)))
            cue, rest = pairs[i + 3 * s]
            if empty:
                life.run(GAP + 2)
            else:
                life.touch(cue, f"{'XYZW'[s]}{i}:cue")
                life.run(GAP - 2)
                life.touch(rest, f"{'XYZW'[s]}{i}")
            life.run(int(wait[v, k + 1]))
    test(-1, (0, 1, 2, 3))
    less = {}
    for what, units in (("no_3", born_in(3)), ("no_old", [u for u in old if u in life.at])):
        h, _ = life.ask_without(units, scenes[0], cues, (1000,), TRIES, seed + 10**6, 3)
        less[what] = {"units": len(units), "hits": np.rint(h[0] * TRIES).astype(int).tolist()}
    place = {int(u): p for p, u in enumerate(life.row)}
    order_of = list(life.ears)
    return {
        "pairs": pairs,
        "scenes": scenes,
        "where": where,
        "parts": plan.parts,
        "stood": stood,
        "tests": tests,
        "births": [[s.t, s.label, s.died, len(s.fired)] for s in life.sparks],
        "left": left,  # which of scene 0's pairs still had a Spark when it came back
        "less": less,
        "hz": seconds(life.rate),
        "ears": [sorted(place[u] for u in e.source.tolist()) for e in life.ears.values()],
        "learned": [[round(t), order_of.index(e), on] for t, e, on in life.learned],
    }


def job(args: tuple[int, tuple[str, ...], str]) -> list[dict[str, Any]]:
    seed, arms, part = args
    return [{"seed": seed, "arm": a, **live(seed, a, PLANS[part])} for a in arms]


def quantities(row: dict[str, Any]) -> dict[str, float]:
    pairs = [(tuple(c), tuple(r)) for c, r in row["pairs"]]
    early = {t["seen"]: t for t in row["tests"] if t["seen"] >= 0}
    whole = [t for t in row["tests"] if t["seen"] < 0]
    q = {f"at{n}": reading(np.array(t["hits"][0], float) / TRIES, pairs, 0)[0]
         for n, t in early.items() if n < 24}  # not every life sees scene 0 that often  # fmt: skip
    for name, t in zip(("one", "two", "end"), whole, strict=True):
        for s in range(4):
            q[f"{name}{s}"] = reading(np.array(t["hits"][s], float) / TRIES, pairs, s)[0]
    for what, got in row["less"].items():
        q[f"end0_{what}"] = reading(np.array(got["hits"], float) / TRIES, pairs, 0)[0]
        q[f"units_{what}"] = float(got["units"])
    q["early"] = float(np.mean([q[f"at{n}"] for n in EARLY if f"at{n}" in q]))
    q["late"] = float(np.mean([q["at16"], q["end0"]])) if "at16" in q else float("nan")
    q["left"] = len(row["left"]) / 3
    ring = [t["rings"] for t in whole]
    q["seat_lost"] = float(ring[1][0] < 0)
    q["same_seat"] = float(ring[2][0] >= 0 and ring[2][0] == ring[0][0])
    ok = np.array(row["stood"]).reshape(len(row["where"]), -1).min(1)
    where, last = np.array(row["where"]), sum(row["parts"][:2])
    mine = ok[last:][where[last:] == 0]
    q["within"] = float(np.argmax(mine) + 1) if mine.any() else float(len(mine) + 1)
    q["heard"] = float(mine[-10:].mean())
    q["alive"] = float(row["tests"][-1]["alive"])
    q["max_hz"] = max(row["hz"])
    return q


if __name__ == "__main__":
    exp1.main(__doc__, ARMS, PLANS, job, quantities, "savings", (8400, 8424))
