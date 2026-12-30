"""Born units that change what makes them fire, by whether they were right.

A born unit fires some 20 ms before what it announces. When the next touch comes, it was

- right, if most of what it announced is touched now,
- wrong, if something else is.

If it was wrong, the entries that made it fire lose a share of their weight. If it was right,
the entries that made it fire share out part of what the unit has lost so far. Nothing here
knows which cue came, or that two cues are alike.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from near import CURRENT, PLACES, SPLIT, Alike, Birth, Fan, Fanned, Places, Touch, UseRule

HERE = Path(__file__).resolve().parent
BIRTH_DIR = HERE.parents[1] / "surprise-birth" / "code"


@lru_cache(maxsize=1)
def lib() -> Any:
    """narrow.c, compiled like grow.c. It works on the same fields, next to grow.c's library."""
    text = (HERE / "narrow.c").read_bytes() + (BIRTH_DIR / "grow.c").read_bytes()
    tag = hashlib.sha256(text).hexdigest()[:16]
    out = Path(tempfile.gettempdir()) / f"sparkbrain-narrow-{os.getuid()}-{tag}.so"
    if not out.exists():
        tmp = out.with_suffix(f".{os.getpid()}")
        cmd = [os.environ.get("CC", "cc"), "-O2", "-ffp-contract=off", "-shared", "-fPIC"]
        where = ["-I", str(BIRTH_DIR), "-o", str(tmp), str(HERE / "narrow.c")]
        subprocess.run([*cmd, *where, "-lm"], check=True)
        tmp.replace(out)
    return ct.CDLL(str(out))


@dataclass(frozen=True)
class Narrow:
    """How a born unit changes its entries."""

    down: float = 0.0  # wrong: the entries that made it fire lose this share
    up: float = 0.0  # right: they share out this much of all the unit has lost
    whom: str = "wrong"
    # wrong: the unit that was wrong | any: a living unit drawn by lot loses instead of it, at
    # as many of its entries (to see whether it matters who does)
    what: str = "all"  # all: any entry | side: only those from next to its cue


@dataclass
class Entry:
    """The entries of one born unit."""

    source: np.ndarray
    late: np.ndarray  # first arrival, ms after the source fired
    born: np.ndarray
    now: np.ndarray
    side: np.ndarray
    right: int = 0  # how often the unit was right, and wrong, so far
    wrong: int = 0
    lead: float = 0.0  # for proven.py: right ahead of wrong, up to a limit,
    seen: tuple[int, int] = (0, 0)  # and the right and wrong already counted in it


class Narrowed(Fanned):
    """Remembers what it wired into each born unit."""

    entries: dict[int, Entry]

    def birth(self, inp: Any, out: Any, **how: Any) -> int:
        unit = super().birth(inp, out, **how)
        if unit >= 0:
            s, own = self.state(), {int(u) for u in inp[0]}
            mine = (s["dst"] == unit) & (s["src"] >= 0) & (s["src"] < SPLIT)
            source, first = np.unique(s["src"][mine], return_index=True)
            weight = s["w"][mine][first]
            row = {u: i for i, u in enumerate(self.receptors)}
            late = {int(u): float(d) for u, d in zip(inp[0], inp[2], strict=True)}
            for u, d in list(late.items()):  # as ``Fanned`` does it
                for i in (row[u] - 1, row[u] + 1):
                    if 0 <= i < PLACES and self.receptors[i] not in own:
                        late[self.receptors[i]] = d
            self.entries[unit] = Entry(
                source, np.array([late[u] for u in source.tolist()]), weight.copy(),
                weight.copy(), np.array([u not in own for u in source.tolist()]),
            )  # fmt: skip
        return unit

    def enter(self, unit: int) -> None:
        e = self.entries[unit]
        for u, w in zip(e.source.tolist(), e.now.tolist(), strict=True):
            lib().sim_enter(self.ptr, unit, u, ct.c_double(w))


class Narrowing(Alike):
    """``Alike`` whose born units change their entries."""

    def __init__(self, seed: int, birth: Birth, fan: Fan, narrow: Narrow, rule: UseRule | None,
                 total_ms: int, topology: int = 41) -> None:  # fmt: skip
        super().__init__(seed, birth, fan, rule, total_ms, topology)
        self.g.__class__ = Narrowed
        self.g.entries = {}
        self.narrow = narrow
        self.lot = np.random.default_rng([seed, 0xB2])
        self.verdicts = [0, 0]  # right, wrong

    def touch(self, places: Places, label: str) -> dict[str, Any]:
        self.settle(self.row[list(places)])
        return super().touch(places, label)

    def feel(self, x: Touch, label: str) -> None:
        if x.span or x.current != CURRENT:  # else ``touch`` does it
            self.settle(self.row[list(x.places)])
        super().feel(x, label)

    def settle(self, units: np.ndarray) -> None:
        """These places are about to be touched: who had announced them, and who others?"""
        now = self.g.t
        for spark in list(self.at.values()):
            due = [t for t in spark.fired[-20:] if abs(t + float(spark.delay[0]) - now) <= 8]
            if not due:
                continue
            right = 2 * int(np.isin(spark.target, units).sum()) > len(spark.target)
            self.verdicts[not right] += 1
            e = self.g.entries[spark.unit]
            e.right, e.wrong = e.right + right, e.wrong + (not right)
            used = self.used(e, due[-1])
            if right:
                self.gain(e, used)
                self.g.enter(spark.unit)
            elif self.narrow.whom == "wrong":
                self.lose(e, used)
                self.g.enter(spark.unit)
            else:
                other = int(self.lot.choice(sorted(self.at)))
                e = self.g.entries[other]
                some = self.lot.permutation(len(e.now))[: int(used.sum())]
                self.lose(e, np.isin(np.arange(len(e.now)), some))
                self.g.enter(other)

    def used(self, e: Entry, fired: float) -> np.ndarray:
        """Which entries had just arrived when the unit fired?"""
        echo = self.g.fan.echo
        got = np.zeros(len(e.source), bool)
        for t, u in self.recent:
            if fired - t > 20 or t > fired:
                continue
            at = t + e.late
            here = (at <= fired + 1e-6) & (at > fired - echo - 2.0)
            got |= (e.source == u) & here
        return got

    def lose(self, e: Entry, used: np.ndarray) -> None:
        if self.narrow.what == "side":
            used = used & e.side
        e.now[used] *= 1.0 - self.narrow.down

    def gain(self, e: Entry, used: np.ndarray) -> None:
        lost, share = float(e.born.sum() - e.now.sum()), float(e.now[used].sum())
        if self.narrow.up and lost > 0 and share > 0:
            e.now[used] += self.narrow.up * lost * e.now[used] / share
