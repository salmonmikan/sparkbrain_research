"""What is only away is kept: it fades slowly, and a wrong seat is not held against its Sparks.

After three hours away the seat of a scene is still there, but most of its Sparks are not
(experiment 9). Two ways they go, looked at in used lives. Their links out fade with time, whether
the scene is there or not. And when the field stands in that seat by mistake, in another scene,
they speak, are wrong, and lose what protects them; 75 of 82 times that one of them was counted
wrong while its scene was away, the ring of its seat went. New (``Still``):

still   while the ring of its seat does not go, a Spark fades this many times more slowly. So it
        ages by the time spent in its scene, hardly by the time spent elsewhere. A Spark whose pair
        the seat has given up is left out: it fades as before, wherever the field is.
mercy   when the field leaves a seat, and in the last ``mercy`` seconds the Sparks of that seat
        were wrong at least as often as right, the seat was the wrong one, not they: what they lost
        in those seconds they get back. Sparks of pairs given up are left out here, too.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import clear  # noqa: F401  (makes the library that is changed further here)
import grow
import numpy as np
from twice import Doubling, Twice

ROOM = 4096  # units
EDITS = [
    ("    int alone;\n", f"    int alone;\n    double still[{ROOM}];\n"),
    ("s->tau * s->slower : s->tau;\n",
     "s->tau * s->slower : s->tau;\n"
     "                        if (s->still[s->src[e]] > 0) tau *= s->still[s->src[e]];\n"),
]  # fmt: skip
MORE = "\n/* The links out of u fade so many times more slowly (0: as they do). */\n" + (
    f"void sim_still(Sim *s, int u, double x) {{ if (u < {ROOM}) s->still[u] = x; }}\n"
)


def _source() -> Path:
    text = grow.SOURCE.read_text()
    for old, new in EDITS:
        if text.count(old) != 1:
            raise RuntimeError(f"the library changed: {old!r} is there {text.count(old)}x")
        text = text.replace(old, new)
    text += MORE
    path = Path(tempfile.gettempdir()) / (
        f"sparkbrain-still-{hashlib.sha256(text.encode()).hexdigest()[:16]}.c"
    )
    if not path.exists():
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text(text)
        part.replace(path)
    return path


if grow._lib is not None:
    raise RuntimeError("import still before any field is made")
grow.SOURCE = _source()


@dataclass(frozen=True)
class Stilling(Doubling):
    still: float = 10.0
    all: bool = False  # the control: every Spark, whether its ring goes or not, given up or not
    mercy: float = 12.0  # seconds before the field leaves a seat that are not held against Sparks
    seated: bool = False  # only Sparks that hear a ring can be away (experiment 10 ran without it:
    #                       a Spark born while no ring went was held still for good)


class Still(Twice):
    shape: Stilling

    def __init__(self, seed: int, shape: Stilling, total_ms: int, topology: int) -> None:
        self.said: list[tuple[float, int, int, bool, int, float]] = []  # when, ring, Spark, ...
        self.ring = -1
        self.pardons: list[tuple[int, int]] = []  # when, how many wrongs were taken back
        super().__init__(seed, shape, total_ms, topology)

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        if self.shape.mercy:
            self.excuse()
        wrong, right = dict(self.wrong), dict(self.right)
        ev = super().touch(places, label)
        for u, n in self.wrong.items() if self.shape.mercy else ():
            good = self.right.get(u, 0.0) > right.get(u, 0.0)
            if good or n > wrong.get(u, 0):
                ring = next((int(r) for r in self.at[u].source if r in self.rings), -1)
                self.said.append((self.g.t, ring, u, good, wrong.get(u, 0), right.get(u, 0.0)))
        self.hold_still()
        return ev

    def excuse(self) -> None:
        """The field left a seat. If its Sparks were more often wrong than right just before, the
        seat was the wrong one, not they: what they lost by it they get back."""
        going = self.going()
        if self.ring in going or not going:
            return
        last, self.ring = self.ring, going[0]
        since = self.g.t - 1000.0 * self.shape.mercy
        late = [x for x in self.said if x[0] > since and x[1] == last]
        self.said = [x for x in self.said if x[0] > since and x[1] != last]
        if 2 * sum(x[3] for x in late) > len(late):
            return
        done: set[int] = set()
        for _, _, u, _, wrong, right in late:
            if u in done or u not in self.at or u in self.old:
                continue
            done.add(u)
            self.wrong[u] = min(wrong, self.wrong.get(u, 0))
            if right > self.right.get(u, 0.0):
                self.protect(u, right)
        if done:
            self.pardons.append((round(self.g.t), len(done)))

    def away(self) -> set[int]:
        """The Sparks whose seat's ring does not go, without those whose pair was given up."""
        going, bare = set(self.going()), self.bare() if self.shape.seated else set()
        return {u for u, s in self.at.items()
                if going.isdisjoint(s.source.tolist()) and u not in self.old
                and u not in bare}  # fmt: skip

    def bare(self) -> set[int]:
        """The Sparks that hear no ring: born while the field stood in no seat."""
        return {u for u, s in self.at.items() if not np.isin(s.source, list(self.rings)).any()}

    def hold_still(self) -> None:
        away = self.away()
        for unit in self.at:
            x = self.shape.still if unit in away or self.shape.all else 0.0
            self.g.lib.sim_still(self.g.ptr, unit, ct.c_double(x))


__all__ = ["Still", "Stilling"]
