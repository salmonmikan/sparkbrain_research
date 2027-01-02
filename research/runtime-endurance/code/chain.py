"""The day of whole.py with orders in it too: three touches in a row, 24 ms apart.

    python research/runtime-endurance/code/chain.py --out OUT --arms refill-ear-best-firm-strict \\
        --wirings 41

25 hours, one life, never reset. An order is three places, then three others, then three others
again; two orders make a set. What a pair's cue brings is read as in whole.py. An order is read as
in research/day-long-plan/notes/measures_20261231.md: one end is touched on a frozen copy; it ran
through if 2 of the 3 places of the middle fire 10 to 40 ms later and 2 of the 3 of the other end
30 to 75 ms later. What counts is the share of tries in the taught way minus the share in the
other way, and every wiring lives twice: in the second life all orders come the other way round.

hours 5, 11, 18   10 minutes M (pairs) and 10 minutes P (orders) in turn, for 59 minutes, then T
                  (pairs) and U (orders) for 10 s each: all sets never seen
hours 12 to 17    nothing
the others        20 minutes R, 10 S, 10 N (pairs never seen), 10 O (orders never seen), 10 nothing
                  What follows the cues of R changes every time, as in whole.py

Read: N and O right after they came and an hour later; M, P, T, U right after and 6 hours later
or a little more; R before and after 10 minutes of each visit; a set never seen for 2 minutes, on a
copy, in a newborn field of the same wiring, and untaught.

With ``--chance`` a cue, and the first touch of an order, comes with one place more of the same
half, drawn anew at every touch (experiment 8); with ``--how less`` one of its places stays away,
with ``--how other`` one is another one of the same half. It is asked with the cues as they are
meant.

``--width`` makes the field, and the number of places, as many times wider (experiment 10);
``--places`` then leaves only so many of them in use.
"""

from __future__ import annotations

import argparse
import ctypes as ct
import gzip
import json
import time
from collections.abc import Callable
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
from day import HOUR, MINUTE, TRIES, World, come, draw, field_links
from life import CURRENT, GAP, WINDOW, Pair, Spark
from relearn import ask
from whole import LEARN, LONG, NOTHING, Day
from wobble import HOW, wobbled

HOURS = 25
Order = tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]
ORDERS = 2  # in a set
STRICT = "-strict"  # a Spark waits for as many of its places as came in half of the comings
ONE = "-one"  # one Spark for a cue and what follows it, though a cue never comes the same twice
WARY = "-wary"  # just after a Spark spoke, a Spark speaks only if all its places come
WARY_MS = 40.0  # as long as what was called up can take to arrive
HUSH = "-hush"  # a Spark that hears only a part of its places is silent if a better one speaks
HUSH_MS = 3.0  # as long as it waits for that
TURN = "-turn"  # of those that hear only a part, one speaks: each waits a time of its own
YOUNG = 10  # comings in which a Spark finds out what its cue is


class Walker(Day):
    def __init__(self, arm: str, wiring: int, chance: float = 0.0, how: str = "more",
                 width: int = 16, places: int = 0,
                 many: int = 1) -> None:  # fmt: skip
        base = arm
        for its in (STRICT, ONE, WARY, HUSH, TURN):
            base = base.replace(its, "")
        self.hurry = many  # so many times as often something comes
        self.width = width  # before the field is made
        super().__init__(base, wiring, chance)
        self.half = World(wiring, width, places).halves[0]
        if STRICT in arm:
            self.birth = replace(self.birth, poor=0.5)
        self.how, self.one, self.turn = how, ONE in arm, TURN in arm
        if WARY in arm:
            self.lib.sim_wary(self.ptr, ct.c_double(WARY_MS))
        if HUSH in arm:
            self.lib.sim_hush(self.ptr, ct.c_double(HUSH_MS))

    def _listen(self, s: Spark, now: int, early: dict[int, float]) -> None:
        super()._listen(s, now, early)
        self.lib.sim_more(self.ptr, s.unit, ct.c_double(len(s.source) / s.enough))
        if self.turn:
            self.lib.sim_later(self.ptr, s.unit, ct.c_double(float(s.number * 5 % 8)))

    def _whose(self, before: list[int], now: list[int]) -> Spark | None:
        """With ONE a coming is a Spark's own if the same touch came after it and two of its places
        are among those that came in a third of the Spark's comings; for a young Spark one place
        is enough. Else each way to lose a place of three would bear a Spark for the same cue."""
        if not self.one:
            return super()._whose(before, now)
        those = []
        for s in self.sparks:
            if s.cue.now == now:
                comings = sum(s.cue.sizes)
                known = {int(u) for u, n, _ in s.cue.count if 3 * n >= comings}
                both = len(known & set(before))
                if both >= (1 if comings < YOUNG else 2):
                    those.append((both, s))
        return max(those, key=lambda x: x[0], default=(0, None))[1]

    def three(self, order: Order, label: str = "") -> None:
        """The runtime's ``pair`` with one touch more."""
        if self.away.random() < self.chance:
            order = (wobbled(order[0], self.half, self.away, self.how), *order[1:])
        self.inject([(i * GAP, r, CURRENT) for i, o in enumerate(order) for r in o])
        self._meet(order[0], label + ":first")
        for i, places in enumerate(order[1:]):
            self.run(GAP - 2)
            self._meet(places, label + (":middle" if i == 0 else ""))


def walk(life: Walker, which: list[Order], label: str, ms: int, rng: np.random.Generator) -> None:
    end = life.t + ms
    while life.t < end - 1600:
        i = int(rng.integers(len(which)))
        life.three(which[i], f"{label}_{i}")
        life.run(int(rng.integers(900, 1500)) // life.hurry)
    life.run(end - life.t)


def goes(
    life: Walker, orders: list[Order], seed: int, each: list[list[float]] | None = None
) -> list[float]:
    """[as taught, the other way]: share of tries that run through, over the orders of a set;
    ``each`` gets the two of every order"""
    out = np.zeros(2)
    for o in orders:
        its = [0.0, 0.0]
        for way, (end, middle, far) in enumerate((o, o[::-1])):
            for k in range(TRIES):
                noise = int(np.random.SeedSequence([seed, k]).generate_state(1)[0])
                twin = life.copy(noise, learns=False)
                twin.run(200)
                twin.inject([(0.0, r, CURRENT) for r in end])
                at = twin.t
                spikes = twin.run(75, every=True)
                through = True
                for places, a, b in ((middle, 10, 40), (far, 30, 75)):
                    units = {life.receptors[p] for p in places}
                    through &= len({u for t, u in spikes if a <= t - at <= b} & units) >= 2
                out[way] += through / TRIES / len(orders)
                its[way] += through
        if each is not None:
            each.append([round(x / TRIES, 4) for x in its])
    return [round(float(x), 4) for x in out]


def alike(life: Walker, order: Order) -> dict[str, list[list[int]]]:
    """How many living Sparks are like the ones an order needs. ``hear``: of its first touch and of
    its last one, those that listen to one, to two and to three of the places. ``step``: of first to
    middle, middle to last, last to middle, middle to first, those that listen to two or three
    places of the one and call two or three (and: at least one) of the other. A place is listened to
    if it came in a third of the Spark's comings."""
    units = [{life.receptors[p] for p in touch} for touch in order]
    hear, step = [[0, 0, 0] for _ in range(2)], [[0, 0] for _ in range(4)]
    for s in life.sparks:
        comings = sum(s.cue.sizes)
        known = {int(u) for u, k, _ in s.cue.count if 3 * k >= comings}
        for row, end in zip(hear, (0, 2), strict=True):
            n = len(known & units[end])
            if n:
                row[n - 1] += 1
        for row, (a, b) in zip(step, ((0, 1), (1, 2), (2, 1), (1, 0)), strict=True):
            if len(known & units[a]) >= 2:
                called = len(units[b] & set(s.target))
                row[0] += called >= 2
                row[1] += called >= 1
    return {"hear": hear, "step": step}


class Sets:
    """No touch of a set is one of those still to be read."""

    def __init__(
        self, wiring: int, back: bool, width: int = 16, places: int = 0, many: int = 1
    ) -> None:
        self.rng = np.random.default_rng([wiring, 8])
        self.halves = World(wiring, width, places).halves
        self.back, self.many, self.size = back, many, 3 * many
        self.now: dict[str, list[Any]] = {}
        self.pairs("R")
        self.pairs("S")
        self.r: list[list[Pair]] = [self.now["R"]]

    def taken(self) -> set[tuple[int, ...]]:
        return {touch for its in self.now.values() for one in its for touch in one}

    def _new(self, make: Callable[[], list[Any]]) -> list[Any]:
        taken = self.taken()
        for _ in range(1_000_000):
            new = make()
            if not {touch for one in new for touch in one} & taken:
                return new
        raise RuntimeError("no such set left")

    def pairs(self, name: str) -> list[Pair]:
        self.now[name] = self._new(lambda: draw(self.rng, self.halves, self.size))
        return self.now[name]

    def orders(self, name: str) -> list[Order]:
        orders = ORDERS * self.many

        def make() -> list[Any]:
            while True:
                ab, cd = (
                    draw(self.rng, self.halves, self.size)[:orders],
                    draw(self.rng, self.halves, self.size)[:orders],
                )
                new = [(a, b, c) for (a, b), (c, _) in zip(ab, cd, strict=True)]
                ends = {x for o in new for x in (o[0], o[2])}
                if len(ends) == 2 * orders and all(not set(o[0]) & set(o[2]) for o in new):
                    return new

        new = self._new(make)
        self.now[name] = [o[::-1] for o in new] if self.back else new
        return self.now[name]

    def other(self) -> list[Pair]:
        """The next continuation of R's cues: shares one place of three at most with the first
        one and the last one."""
        first, last = self.r[0], self.r[-1]
        while True:
            new = draw(self.rng, self.halves, self.size)
            if all(len(set(n[1]) & set(o[1])) <= 1 for r in (first, last)
                   for n, o in zip(new, r, strict=True)):  # fmt: skip
                self.r.append([(o[0], n[1]) for o, n in zip(first, new, strict=True)])
                return self.r[-1]


def named(
    arm: str, chance: float, how: str = "more", width: int = 16, places: int = 0, many: int = 1
) -> str:
    size = (
        (f"-w{width}" if width != 16 else "")
        + (f"p{places}" if places else "")
        + (f"x{many}" if many > 1 else "")
    )
    return arm + size + (f"-{how}" if chance else "")


def lived(args: tuple[str, int, bool, float, str, int, int, int]) -> dict[str, Any]:
    arm, wiring, back, chance, kind, width, places, many = args
    began = time.time()
    sets, rng = Sets(wiring, back, width, places, many), np.random.default_rng([wiring, 4])
    life = Walker(arm, wiring, chance, kind, width, places, many)
    life.run(10_000)
    life.counts[:] = 0
    rows: list[dict[str, Any]] = []
    hz: list[float] = []
    looks = 0

    def look(*which: list[Pair]) -> list[list[float]]:
        nonlocal looks
        looks += 1
        return ask(life, list(which), wiring * 1000 + looks)

    def through(which: list[Order]) -> list[float]:
        nonlocal looks
        looks += 1
        return goes(life, which, wiring * 1000 + looks)

    def count() -> None:
        hz.append(round(float(life.counts.sum() / life.n / 600), 4))
        life.counts[:] = 0

    def ten(how: Any = None, what: Any = None, label: str = "", rest: int = 0) -> None:
        """10 minutes; ``rest``: ms at the end that are left for something else"""
        if how:
            how(life, what, label, 10 * MINUTE - rest, rng)
        else:
            life.run(10 * MINUTE)
        if not rest:
            count()

    def learn(hour: int) -> dict[str, Any]:
        """in this field, in a newborn one, and in this one if nothing is taught"""
        out: dict[str, Any] = {}
        ways: list[list[list[float]]] = []

        def one_by_one(x: Walker, its: list[Order], seed: int) -> list[float]:
            ways.append([])
            return goes(x, its, seed, ways[-1])

        for name, its, how, read in (
            ("pairs", sets.pairs("L"), come, lambda x, i, s: ask(x, [i], s)[0]),
            ("orders", sets.orders("L"), walk, one_by_one),
        ):
            seed = wiring * 1000 + 500 + hour
            got = []
            newborn = Walker(arm, wiring, chance, kind, width, places, many)
            for twin in (life.copy(wiring * 1000 + hour, learns=True), newborn):
                if twin.t == 0:
                    twin.run(10_000)
                how(twin, its, "new", 2 * MINUTE, np.random.default_rng([wiring, 5, hour]))
                got.append(read(twin, its, seed))
            out[name] = [*got, read(life, its, seed)]
            if name == "orders":  # of every order, here and in the newborn field
                out["each"] = {"alike": [alike(life, x) for x in its], "ways": ways[:2]}
        del sets.now["L"]
        return out

    n: list[Pair] = []  # of the hour before
    o: list[Order] = []
    turn, was = 0, sets.pairs("R0")
    del sets.now["R0"]
    was = [(c[0], w[1]) for c, w in zip(sets.r[0], was, strict=True)]  # never comes
    first = sets.r[0]
    for hour in range(HOURS):
        row: dict[str, Any] = {"hour": hour}
        old = {k: sets.now.get(k, []) for k in "MTPU"}  # in hour 11 new ones come before the read
        if hour in LONG:
            for k in ("M", "T"):
                sets.pairs(k)
            for k in ("P", "U"):
                sets.orders(k)
            m, p, t, u = (sets.now[k] for k in "MPTU")
            for k in range(6):
                how, what, label = (come, m, "M") if k % 2 == 0 else (walk, p, "P")
                ten(how, what, label, rest=MINUTE if k == 5 else 0)
                if k == 3:
                    row["N"] = [None, look(n)[0]]
                if k == 4:
                    row["O"] = [None, through(o)]
            row["now"] = {"M": look(m)[0], "P": through(p)}
            come(life, t, "T", 10_000, rng)
            walk(life, u, "U", 10_000, rng)
            row["now"] |= {"T": look(t)[0], "U": through(u)}
            life.run(MINUTE - 20_000)
            count()
        elif hour in NOTHING:
            for _ in range(6):
                ten()
        else:
            its = first if turn % 2 == 0 else sets.other()
            row |= {"turn": turn, "before": look(its, was)}
            ten(come, its, "R")
            row["ten"] = look(its, was)
            ten(come, its, "R")
            was, sets.now["R"] = its, its + first
            ten(come, sets.now["S"], "S")
            new = sets.pairs("N")
            sets.now["N-"] = n
            ten(come, new, "N")
            row["S"] = look(sets.now["S"])[0]
            row["N"] = [look(new)[0], look(n)[0] if n else None]
            order = sets.orders("O")
            sets.now["O-"] = o
            ten(walk, order, "O")
            row["O"] = [through(order), through(o) if o else None]
            n, o = new, order
            ten()
            turn += 1
        if hour + 1 in LEARN:
            row["learn"] = learn(hour + 1)
        if hour - 6 in LONG:
            row["later"] = {k: look(old[k])[0] for k in "MT"}
            row["later"] |= {k: through(old[k]) for k in "PU"}
            if hour in LONG:  # how many of their touches are touches of what came this hour
                its = {x for k in "MTPU" for one in sets.now[k] for x in one}
                row["again"] = {k: sum(x in its for one in old[k] for x in one) for k in "MTPU"}
        rel, _ = field_links(life)
        row |= {"sparks": len(life.sparks), "held": sum(h >= 0.5 for h in life.held.values()),
                "links": round(float((rel >= 0.01).mean()), 4)}  # fmt: skip
        rows.append(row)
    assert life.t == 10_000 + HOURS * HOUR
    return {"arm": named(arm, chance, kind, width, places, many), "wiring": wiring, "back": back,
            "chance": chance, "hours": rows, "hz": hz, "top_hz": life.top / life.n * 1000 / WINDOW,
            "took_s": time.time() - began}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arms", nargs="+", default=["refill-ear-best-firm"])
    ap.add_argument("--wirings", type=int, nargs="+", required=True)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--chance", type=float, default=0.0, help="that a cue comes changed")
    ap.add_argument("--how", default="more", choices=HOW, help="a place other, less or more")
    ap.add_argument("--width", type=int, default=16, help="of the field, 8 units deep")
    ap.add_argument("--places", type=int, default=0, help="touched ones; 0: all of the width")
    ap.add_argument("--many", type=int, default=1, help="times as many things, as often each")
    a = ap.parse_args()
    lives = a.out / "lives"
    lives.mkdir(parents=True, exist_ok=True)

    def at(name: str, back: bool, wiring: int) -> Path:
        return lives / f"{name}_{'back' if back else 'on'}_{wiring}.json.gz"

    how = (a.chance, a.how, a.width, a.places, a.many)
    for path in (at(named(arm, *how), b, w)
                 for w in a.wirings for arm in a.arms for b in (False, True)):  # fmt: skip
        if path.exists():  # the name does not say how often a cue came changed
            was = json.loads(gzip.decompress(path.read_bytes())).get("chance", 0.0)
            if was != a.chance:
                raise SystemExit(f"{path.name}: --chance was {was}, not {a.chance}")
    todo = [(arm, w, b, *how) for w in a.wirings for arm in a.arms for b in (False, True)
            if not at(named(arm, *how), b, w).exists()]  # fmt: skip
    with Pool(a.jobs, maxtasksperchild=1) as pool:
        for r in pool.imap_unordered(lived, todo):
            path = at(r["arm"], r["back"], r["wiring"])
            text = json.dumps(r, separators=(",", ":")).encode()
            path.with_suffix(".tmp").write_bytes(gzip.compress(text, mtime=0))
            path.with_suffix(".tmp").replace(path)
            print(path.name, round(r["took_s"]), "s", flush=True)


if __name__ == "__main__":
    main()
