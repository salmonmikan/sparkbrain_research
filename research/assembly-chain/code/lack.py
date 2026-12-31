"""New connections only where they are missing: a unit that input makes fire, though little of what
fired shortly before could have made it fire, gets connections from what fired shortly before.

At every firing within ``open_ms`` after the signal "something came in", the unit adds up the
weights of its exciting connections from units that last fired ``gap_ms`` to ``Growth.reach_ms``
earlier. As long as that is less than ``goal``, up to ``step`` connections appear, their sources
drawn by lot from the units that fired in that span. ``goal=inf`` drops the condition (grows at
every such firing). Nothing here says which place was poked or what order is taught. How many a unit
can get in all and how strong they start is in ``grow.Growth``. ``use(live, Lack(...), seed)`` after
``grow.use``.
Test: test_lack.py.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import fast
import nerve
import split


@dataclass(frozen=True)
class Lack:
    goal: float = 2.0
    gap_ms: float = 25.0
    step: int = 2
    open_ms: float = 15.0


HEAD = "static void sprout(Sim *s, double t, int u, double much, int by) {\n"
NEW = """static void sprout_lack(Sim *s, double t, int u) {
    int heard = 0, can = 0;
    for (int i = 0; i < s->kicks; i++) {
        double gone = t - s->kick[i].t;
        heard |= 0 <= gone && gone <= s->heard;
    }
    if (!heard || s->births[u] >= s->most) return;
    double from = t - s->reach, to = t - s->gap, given = 0;
    for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) {
        int e = s->in_idx[j]; double l = s->last[s->src[e]];
        if (s->w0[e] != 0 && s->w[e] > 0 && from <= l && l <= to) given += s->w[e];
    }
    for (int v = 0; v < s->n; v++) {
        int e = s->pair[v * s->n + u];
        if (v == u || e < 0 || !(from <= s->last[v] && s->last[v] <= to)) continue;
        s->count[e] += 1;
        if (s->count[e] >= s->need && s->w0[e] == 0) s->can[can++] = e;
    }
    for (int k = 0; k < s->step && can && given < s->goal && s->births[u] < s->most; k++) {
        s->toss = s->toss * 6364136223846793005ULL + 1442695040888963407ULL;
        int i = (int)((s->toss >> 33) % can), e = s->can[i];
        s->can[i] = s->can[--can];
        s->births[u]++; s->spent[e] = 1;
        s->w[e] = s->w0[e] = s->newborn; given += s->newborn;
    }
}
"""
CALL = "    if (s->can) { sprout_lack(s, t, u); return; }\n"
SET = "void sim_tally("
TELL = """void sim_lack(Sim *s, double goal, double gap, int step, double heard) {
    s->goal = goal; s->gap = gap; s->step = step; s->heard = heard;
    s->can = realloc(s->can, 4 * (size_t)s->n);
}
"""
FIELD = "    int nerves, signal, lines;"
FIELDS = "    double goal, gap, heard; int step, *can;\n"
KEEP = "if (s->kick[i].t >= s->t - s->open - s->late) s->kick"
LONGER = KEEP.replace("s->late)", "s->late - s->heard)")
END = "    free(s->mark);"
EDITS = (
    (HEAD, NEW + HEAD + CALL),
    (SET, TELL + SET),
    (FIELD, FIELDS + FIELD),
    (KEEP, LONGER),
    (END, "    free(s->can);\n" + END),
)


def _edits() -> list[tuple[str, str]]:
    out, seen = [], [0] * len(EDITS)
    for old, new in nerve._edits():
        for i, (a, b) in enumerate(EDITS):
            seen[i] += new.count(a)
            new = new.replace(a, b)
        out.append((old, new))
    if seen != [1] * len(EDITS):
        raise RuntimeError(f"nerve.py changed, places found: {seen}")
    return out


def install() -> None:
    """From here on this process runs ``FastLive`` on the library that also knows this rule."""
    split.install(_edits(), "lacks")
    fast._lib.grows = fast._lib.causes = fast._lib.nerves = True


def use(live: Any, c: Lack, seed: int) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "lacks", False):
        raise RuntimeError("call lack.install() before the field is made")
    nerve.use(live, nerve.Nerve(), seed)  # keeps the times of the signals; its own rule is not used
    numbers = (ct.c_double(c.goal), ct.c_double(c.gap_ms), c.step, ct.c_double(c.open_ms))
    live.lib.sim_lack(live.ptr, *numbers)
