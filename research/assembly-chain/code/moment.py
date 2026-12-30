"""New connections only in the moment after something came in: one signal for the whole field.

caused.py knows which unit was poked and which connections were there from the start. Here the
field is told only *that* a stimulus arrived, not where: ``use(live, Moment(...))``, after
``grow.use``, counts a pair for growth only if its later firing falls between ``after_ms`` and
``after_ms + open_ms`` behind an arrival, whichever unit it is. ``after_ms`` above 0 opens the
same length of time too late, to see whether the moment matters. Test: test_moment.py.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import caused
import fast
import split


@dataclass(frozen=True)
class Moment:
    open_ms: float = 10.0
    after_ms: float = 0.0


OLD = "static int cause(const Sim *s, double t, int u) {\n"
NEW = """static int cause(const Sim *s, double t, int u) {
    if (s->news > 0) {
        for (int i = 0; i < s->kicks; i++) {
            double gone = t - s->kick[i].t - s->late;
            if (0 <= gone && gone <= s->news) return 2;
        }
        return 0;
    }
"""
KEEP = "if (s->kick[i].t >= s->t) s->kick"
LONGER = "if (s->kick[i].t >= s->t - s->news - s->late) s->kick"
SET = "void sim_tally("
OPEN = "void sim_news(Sim *s, double open, double late) { s->news = open; s->late = late; }\n"


def _edits() -> list[tuple[str, str]]:
    out, seen = [], [0, 0, 0]
    for old, new in caused.EDITS:
        for i, (a, b) in enumerate(((OLD, NEW), (KEEP, LONGER), (SET, OPEN + SET))):
            seen[i] += new.count(a)
            new = new.replace(a, b)
        out.append((old, new.replace(caused.FIELDS, caused.FIELDS + "    double news, late;\n")))
    if seen != [1, 1, 1]:
        raise RuntimeError(f"caused.py changed, places found: {seen}")
    return out


def install() -> None:
    """From here on this process runs ``FastLive`` on the library that also knows moments."""
    split.install(_edits(), "moments")
    fast._lib.grows = fast._lib.causes = True


def use(live: Any, m: Moment, seed: int) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "moments", False):
        raise RuntimeError("call moment.install() before the field is made")
    caused.use(live, caused.Caused("target"), seed)
    live.lib.sim_news(live.ptr, ct.c_double(m.open_ms), ct.c_double(m.after_ms))
