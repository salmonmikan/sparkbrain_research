"""One day that asks for all four at once: learning, memory, forgetting and adapting.

    python research/runtime-endurance/code/whole.py --out OUT --wirings 41

The measures are those of research/day-long-plan/notes/measures_20261231.md, for what follows
what (not for orders of places). 25 hours, one life, never reset:

hours 5, 11, 18   M1, M2, M3: a set never seen comes for 59 minutes, then another one (T) for 10 s
hours 12 to 17    nothing
the others        20 minutes R, 10 minutes S, 10 minutes a set never seen (N), 20 minutes nothing.
                  What follows the cues of R changes every time: every other time it is the
                  first one again, in between one that never came

What is read ([early, whole] as in relearn.py, always on copies that do not learn):

before  R just before its visit: what a field that learns nothing more would say after the change
ten     R 10 minutes into its visit
after   S, N, and the N of the hour before, 40 minutes into the hour
M, T    right after they came and 6 hours later
learn   a set never seen, for 2 minutes, on a copy, and in a newborn field of the same wiring;
        and the same set on a copy that was not taught
"""

from __future__ import annotations

import argparse
import ctypes as ct
import gzip
import json
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from day import HOUR, MINUTE, World, come, draw, field_links
from late import FORMS, LateLife
from life import WINDOW, Pair, Spark
from relearn import ask
from wobble import wobbled

HOURS = 25
LONG = {5: 1, 11: 2, 18: 3}  # hour -> which M
NOTHING = range(12, 18)
LEARN = (1, 2, 6, 12, 24)
KEEPS = "-keeps"  # the same form, but nothing fades
FIRM = "-firm"  # the same form, but a Spark speaks as loud as ever until it dies


class Day(LateLife):
    """A life whose cues come with one place more, by the chance ``chance``."""

    how = "more"  # comes one place more than meant, or "less", or "other"

    def __init__(self, arm: str, wiring: int, chance: float) -> None:
        form = FORMS[arm.removesuffix(KEEPS).removesuffix(FIRM)]
        self.firm, self.left = arm.endswith(FIRM), dict[int, float]()
        if arm.endswith(KEEPS):
            form = replace(form, rule=replace(form.rule, forget=1e-9))
        super().__init__(form, wiring, wiring)
        self.half, self.chance = World(wiring).halves[0], chance
        self.away = np.random.default_rng([wiring, 9])
        if arm.endswith(KEEPS):  # Life gives the links of Sparks their own speed: here too none
            self.lib.sim_slower(self.ptr, ct.c_double(1.0))
        if self.firm:  # its links stay as they are; ``left`` is what they would have faded to
            self.lib.sim_slower(self.ptr, ct.c_double(1e12))

    def copy(self, noise_seed: int, *, learns: bool) -> Day:
        twin = super().copy(noise_seed, learns=learns)
        assert isinstance(twin, Day)
        twin.away, twin.left = np.random.default_rng([noise_seed, 9]), dict(self.left)
        twin.firm = self.firm and learns
        return twin

    def _keep(self, its: Spark | None, those: list[tuple[Spark, list[int]]]) -> bool:
        before = {s.number: s.right for s in self.sparks}
        kept = super()._keep(its, those)
        self.left.update({s.number: 1.0 for s in self.sparks if s.right > before[s.number]})
        return kept

    def _reap(self) -> None:
        """once a second"""
        super()._reap()
        if not self.firm:
            return
        for s in list(self.sparks):
            fades = self.birth.tau_ms * (1 + self.birth.hold * s.right)
            left = self.left[s.number] = self.left.get(s.number, 1.0) * np.exp(-1000 / fades)
            if left < self.birth.die:
                self.lib.sim_death(self.ptr, s.unit)
                self.sparks.remove(s)
                self.deaths.append((s.born_ms, s.label, self.t))
                for its in (self.left, self.held, self.heard):
                    its.pop(s.number, None)

    def pair(self, what: Pair, label: str = "") -> None:
        if self.away.random() < self.chance:
            what = (wobbled(what[0], self.half, self.away, self.how), what[1])
        super().pair(what, label)


class Sets:
    """Every set of the day; no cue is that of another one, but N has only the last two to mind."""

    def __init__(self, wiring: int) -> None:
        self.rng, self.halves = np.random.default_rng([wiring, 6]), World(wiring).halves
        self.lasting: list[Pair] = []
        for name in ("R", "S", "M1", "M2", "M3", "T1", "T2", "T3"):
            new = self.fresh([])
            setattr(self, name, new)
            self.lasting += new
        self.r = [self.R]
        self.n: list[list[Pair]] = []
        while len(self.r) < HOURS // 2:  # what follows shares one place of three at most with
            new = draw(self.rng, self.halves)  # the first ones and with the last ones
            if all(len(set(n[1]) & set(o[1])) <= 1 for r in (self.R, self.r[-1])
                   for n, o in zip(new, r, strict=True)):  # fmt: skip
                self.r.append([(o[0], n[1]) for o, n in zip(self.R, new, strict=True)])

    def fresh(self, others: list[Pair]) -> list[Pair]:
        while True:
            new = draw(self.rng, self.halves)
            if not {p[0] for p in new} & {p[0] for p in self.lasting + others}:
                return new


def lived(args: tuple[str, int, float]) -> dict[str, Any]:
    arm, wiring, chance = args
    began = time.time()
    sets, rng = Sets(wiring), np.random.default_rng([wiring, 4])
    life = Day(arm, wiring, chance)
    life.run(10_000)
    life.counts[:] = 0
    new: list[list[Pair]] = [sets.fresh([])]
    rows: list[dict[str, Any]] = []
    row: dict[str, Any] = {}
    hz: list[float] = []
    looks = 0

    def look(*which: list[Pair]) -> list[list[float]]:
        nonlocal looks
        looks += 1
        return ask(life, list(which), wiring * 1000 + looks)

    def ten(what: list[Pair] | None, label: str = "", rest: int = 0) -> None:
        """10 minutes; ``rest``: ms of it at the end in which nothing comes"""
        if what:
            come(life, what, label, 10 * MINUTE - rest, rng)
        else:
            life.run(10 * MINUTE)
        if not rest:
            count()

    def count() -> None:
        hz.append(round(float(life.counts.sum() / 128 / 600), 4))
        life.counts[:] = 0

    def learn(hour: int) -> list[list[float]]:
        """in this field, in a newborn one, and in this one if nothing is taught"""
        its = sets.fresh(new[-1])
        out: list[list[float]] = []
        for twin in (life.copy(wiring * 1000 + hour, learns=True), Day(arm, wiring, chance)):
            if twin.t == 0:
                twin.run(10_000)
            come(twin, its, "new", 2 * MINUTE, np.random.default_rng([wiring, 5, hour]))
            out.append(ask(twin, [its], wiring * 1000 + 500 + hour)[0])
        return [*out, ask(life, [its], wiring * 1000 + 500 + hour)[0]]

    turn = 0
    for hour in range(HOURS):
        row = {"hour": hour}
        if hour in LONG:
            m, t = (getattr(sets, f"{k}{LONG[hour]}") for k in "MT")
            for k in range(6):
                ten(m, f"M{LONG[hour]}", rest=MINUTE if k == 5 else 0)
                if k == 3:
                    row["after"] = look(sets.S, new[-1], new[-1])
            row["M_now"] = look(m)[0]
            come(life, t, f"T{LONG[hour]}", 10_000, rng)
            row["T_now"] = look(t)[0]
            life.run(MINUTE - 10_000)
            count()
        elif hour in NOTHING:
            for _ in range(6):
                ten(None)
        else:
            its = sets.r[0] if turn % 2 == 0 else sets.r[(turn + 1) // 2]
            was = sets.r[turn // 2] if turn % 2 == 0 else sets.r[0]
            row |= {"turn": turn, "before": look(its, was)}
            ten(its, f"R{turn}")
            row["ten"] = look(its, was)
            ten(its, f"R{turn}")
            ten(sets.S, "S")
            last = new[-1]
            new.append(sets.fresh([*last, *(new[-2] if len(new) > 1 else [])]))
            ten(new[-1], f"N{hour}")
            row["after"] = look(sets.S, new[-1], last)
            ten(None)
            ten(None)
            turn += 1
        if hour + 1 in LEARN:
            row["learn"] = learn(hour + 1)
        for at, k in LONG.items():
            if hour == at + 6:  # its end is 6 hours after that of the hour M came in
                row["M_6h"], row["T_6h"] = look(getattr(sets, f"M{k}"), getattr(sets, f"T{k}"))
        rel, _ = field_links(life)
        row |= {"sparks": len(life.sparks), "held": sum(h >= 0.5 for h in life.held.values()),
                "links": round(float((rel >= 0.01).mean()), 4)}  # fmt: skip
        rows.append(row)
    assert life.t == 10_000 + HOURS * HOUR
    return {"arm": arm, "wiring": wiring, "wobble": chance, "hours": rows, "hz": hz,
            "top_hz": life.top / 128 * 1000 / WINDOW, "took_s": time.time() - began}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill-ear-best"])
    ap.add_argument("--wobble", type=int, nargs="+", default=[1], choices=(0, 1))
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)

    def at(arm: str, chance: float, wiring: int) -> Path:
        return lives / f"{arm}_{'more' if chance else 'clean'}_{wiring}.json.gz"

    todo = [(arm, w, float(c)) for w in a.wirings for c in a.wobble for arm in a.arms
            if not at(arm, c, w).exists()]  # fmt: skip
    with Pool(a.jobs, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(lived, todo):
            path = at(r["arm"], r["wobble"], r["wiring"])
            text = json.dumps(r, separators=(",", ":")).encode()
            path.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            path.with_suffix(".tmp").replace(path)
            print(path.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
