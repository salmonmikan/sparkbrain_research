"""A connection whose target stays silent after its source fired gets weaker.

Growth (grow.py) and the use rule (fast.c) only count the times when one unit fires after the
other. ``use(live, Miss(...))``, after ``grow.use``, also counts the times when it does not:

  miss    ``reach_ms`` after a source fired, every excitatory connection from it whose target has
          not fired since loses ``loss`` of its weight; x ``idle`` if no input was arriving when
          the source fired, like everything else that is learned.

A connection so settles where what it gains when followed equals what it loses when not.
``lot``: what each miss would take is taken from another connection of the same source, drawn by
lot, so that as much is lost, from the same sources, at the same time. Only firing times enter;
nothing here knows of places, orders or Assemblies. Without ``use`` a life is what grow.py gives
(test_miss.py).
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import fast
import grow
import split


@dataclass(frozen=True)
class Miss:
    loss: float = 0.05
    reach_ms: float = 60.0
    new_only: bool = False
    lot: bool = False


FIELDS = """    double loss, after, taken; int only_new; unsigned long long draw;
    Spike *wait; double *worth; int head, tail_, room_;
"""
CODE = """
static void note(Sim *s, double t, int u, double much) {
    if (s->tail_ == s->room_) {
        s->room_ = s->room_ ? 2 * s->room_ : 4096;
        s->wait = realloc(s->wait, sizeof(Spike) * s->room_);
        s->worth = realloc(s->worth, 8 * (size_t)s->room_);
    }
    s->wait[s->tail_].t = t; s->wait[s->tail_].u = u; s->worth[s->tail_++] = much;
}
static int fades(const Sim *s, int e) {
    return s->w0[e] > 0 && s->w[e] > 0 && !(s->only_new && e < s->old);
}
static void misses(Sim *s) {
    for (; s->head < s->tail_ && s->wait[s->head].t + s->after <= s->t; s->head++) {
        double t = s->wait[s->head].t, much = s->worth[s->head];
        int u = s->wait[s->head].u, a = s->out_ptr[u], b = s->out_ptr[u + 1], k = 0;
        if (s->draw) for (int j = a; j < b; j++) k += fades(s, s->out_idx[j]);
        for (int j = a; j < b; j++) {
            int e = s->out_idx[j];
            if (!fades(s, e) || s->last[s->dst[e]] > t) continue;
            double off = s->w[e] * s->loss * much;
            if (s->draw) {
                s->draw = s->draw * 6364136223846793005ULL + 1442695040888963407ULL;
                int pick = (int)((s->draw >> 33) % k);
                for (int i = a; i < b; i++)
                    if (fades(s, s->out_idx[i]) && pick-- == 0) { e = s->out_idx[i]; break; }
                if (off > 0.99 * s->w[e]) off = 0.99 * s->w[e];
            }
            s->w[e] -= off; s->taken += off;
        }
    }
}
void sim_misses(Sim *s, double loss, double after, int only_new, unsigned long long draw) {
    s->loss = loss; s->after = after; s->only_new = only_new; s->draw = draw;
}
double sim_taken(const Sim *s) { return s->taken; }
"""
LAST = "            s->last[u] = t;\n        }\n"
COUNT = """            s->last[u] = t;
            if (learn && s->loss > 0) note(s, t, u, s->t <= s->busy_until ? 1.0 : s->idle);
        }
        if (s->loss > 0) misses(s);
"""
CLEAR = "    free(s->wait); free(s->worth);\n"
EDITS = [
    *grow.EDITS,
    (grow.END, CLEAR + grow.END),
    (grow.FIELD, FIELDS + grow.FIELD),
    (grow.RUN, CODE + grow.RUN),
    (LAST, COUNT),
]


def install() -> None:
    """From here on this process runs ``FastLive`` on the library that knows growth and misses."""
    split.install(EDITS, "misses")
    fast._lib.grows = True
    fast._lib.sim_taken.restype = ct.c_double


def use(live: Any, m: Miss, seed: int) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "misses", False):
        raise RuntimeError("call miss.install() before the field is made")
    draw = (2 * seed + 1) * 1181783497276652981 % 2**64 if m.lot else 0
    live.lib.sim_misses(
        live.ptr, ct.c_double(m.loss), ct.c_double(m.reach_ms), int(m.new_only),
        ct.c_ulonglong(draw),
    )  # fmt: skip


def taken(live: Any) -> float:
    """All the weight that misses took so far."""
    return float(live.lib.sim_taken(live.ptr))
