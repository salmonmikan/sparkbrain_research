"""New connections only where input is arriving, told by things a unit can know by itself.

caused.py is told which units were poked. Here nothing says where a stimulus landed. A receptor's
firing stands for input if it falls within ``open_ms`` after the one signal the whole field gets
("something came in", as in moment.py); with ``signal=False`` every receptor firing does. A pair
counts for growth if its later firing is such a receptor's, or came within 10 ms after such a
receptor's spike arrived over a connection that was there from the start (``lines``: from so many
receptors, all within those 10 ms). ``after_ms`` opens the
signal too late, to see whether it matters. ``use(live, Nerve(...))`` after ``grow.use``.
Test: test_nerve.py.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import caused
import fast
import split


@dataclass(frozen=True)
class Nerve:
    receptors: int = 48  # units 0 .. receptors - 1
    signal: bool = True
    open_ms: float = 1.0
    after_ms: float = 0.0
    lines: int = 1  # so many receptors' spikes must have arrived together
    within_ms: float = 10.0


OLD = (
    "    for (int i = 0; i < s->kicks; i++) if (s->kick[i].u == u && s->kick[i].t == t) return 1;\n"
)
NEW = """    int met = 0;
    if (s->nerves > 0) {
        if (u < s->nerves) {
            if (!s->signal) return 1;
            for (int i = 0; i < s->kicks; i++) {
                double gone = t - s->kick[i].t - s->late;
                if (0 <= gone && gone <= s->open) return 1;
            }
        }
    } else
"""
KEEP = "if (s->kick[i].t >= s->t) s->kick"
LONGER = "if (s->kick[i].t >= s->t - s->open - s->late) s->kick"
HIT = "        if (t - s->within <= at && at <= t) return 2;\n"
HITS = HIT.replace("at <= t)", "at <= t && ++met >= (s->nerves ? s->lines : 1))")
SET = "void sim_tally("
TELL = """void sim_nerves(Sim *s, int nerves, int signal, double open, double late,
                int lines) {
    s->lines = lines; s->nerves = nerves; s->signal = signal; s->open = open; s->late = late;
}
"""


EDITS = ((OLD, NEW + OLD), (KEEP, LONGER), (HIT, HITS), (SET, TELL + SET))


def _edits() -> list[tuple[str, str]]:
    out, seen = [], [0, 0, 0, 0]
    for old, new in caused.EDITS:
        for i, (a, b) in enumerate(EDITS):
            seen[i] += new.count(a)
            new = new.replace(a, b)
        fields = caused.FIELDS + "    int nerves, signal, lines; double open, late;\n"
        out.append((old, new.replace(caused.FIELDS, fields)))
    if seen != [1, 1, 1, 1]:
        raise RuntimeError(f"caused.py changed, places found: {seen}")
    return out


def install() -> None:
    """From here on this process runs ``FastLive`` on the library that also knows nerves."""
    split.install(_edits(), "nerves")
    fast._lib.grows = fast._lib.causes = True


def use(live: Any, m: Nerve, seed: int) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "nerves", False):
        raise RuntimeError("call nerve.install() before the field is made")
    caused.use(live, caused.Caused("target", m.within_ms, kept=True), seed)
    live.lib.sim_nerves(
        live.ptr,
        m.receptors,
        int(m.signal),
        ct.c_double(m.open_ms),
        ct.c_double(m.after_ms),
        m.lines,
    )
