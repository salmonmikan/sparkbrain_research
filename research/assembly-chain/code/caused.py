"""New connections only from firing that the stimulus caused directly.

Growth (grow.py) counts every time one unit fires after another. ``use(live, Caused(...))``,
after ``grow.use``, tells three kinds of firing apart, by times alone:

  1  a receptor fired at the very moment it was poked,
  2  a unit fired within ``within_ms`` after the spike of such a receptor reached it over a
     connection that was there from the start,
  0  everything else: firing that spread further, and the field's own.

``which`` says whose firing has to be 1 or 2 for the pair to be counted: "target", "source",
"both", or "all" (nothing is left out, only the tally is kept). ``share``: instead, a pair is
counted with this probability, by lot, whatever caused the firing. The rule that changes
connections that are already there stays as it is.

``kept``: for 2, remember when each receptor was last fired *by a poke*, even if it fired again on
its own since. Without it only the receptor's latest firing is looked at, so a poke is forgotten
once the receptor fires again; experiment 11 ran this way by mistake and missed about a quarter of
the directly caused firing (../notes/exp11_20261230.md). Kept as an option so that its numbers can
be made again. Without ``use`` a life is what grow.py gives
(test_caused.py).
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
from typing import Any

import fast
import grow
import numpy as np
import split

WHICH = ("all", "target", "source", "both")


@dataclass(frozen=True)
class Caused:
    which: str = "both"
    within_ms: float = 10.0
    share: float | None = None
    kept: bool = False


FIELDS = """    int marks, which, kicks, kickroom, kept; double within, odds, *tally, *hit;
    char *mark; Spike *kick; unsigned long long toss;
"""
CODE = """
static int cause(const Sim *s, double t, int u) {
    for (int i = 0; i < s->kicks; i++) if (s->kick[i].u == u && s->kick[i].t == t) return 1;
    for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) {
        int e = s->in_idx[j], v = s->src[e];
        if (e >= s->old || s->w[e] <= 0 || (!s->kept && s->mark[v] != 1)) continue;
        double at = (s->kept ? s->hit[v] : s->last[v]) + s->delay[e];
        if (t - s->within <= at && at <= t) return 2;
    }
    return 0;
}
/* does this pair (v fired, then u) count for growth? */
static int counts_(Sim *s, int v, int by) {
    if (s->odds >= 0) {
        s->toss = s->toss * 6364136223846793005ULL + 1442695040888963407ULL;
        return (s->toss >> 33) < s->odds * 2147483648.0;
    }
    return (!(s->which & 1) || by) && (!(s->which & 2) || s->mark[v]);
}
"""
SET = """
void sim_causes(Sim *s, int which, double within, double odds, unsigned long long toss,
                int kept) {
    s->marks = 1; s->which = which; s->within = within; s->odds = odds; s->toss = toss;
    s->mark = calloc(s->n, 1); s->tally = calloc((size_t)s->m * 4, 8);
    s->kept = kept; s->hit = malloc(8 * s->n);
    for (int i = 0; i < s->n; i++) s->hit[i] = -1e9;
}
void sim_tally(const Sim *s, double *out) { memcpy(out, s->tally, 32 * (size_t)s->m); }
"""
HEAD = "static void sprout(Sim *s, double t, int u, double much) {\n"
SKIP = "        if (v == u || !(t - s->reach <= l && l < t)) continue;\n"
GATE = "        if (s->marks && !counts_(s, v, by)) continue;\n"
UP = "        s->count[on] += much;\n"
TALLY = """        if (s->marks && !s->spent[on])
            s->tally[4 * on + 2 * (s->mark[v] > 0) + (by > 0)] += much;
"""
CALL = "sprout(s, t, u, s->t <= s->busy_until ? 1.0 : s->idle);\n"
LAST = "            s->last[u] = t;\n        }\n"
MARK = "            if (s->marks) { s->mark[u] = by; if (by == 1) s->hit[u] = t; }\n"
SPIKE = "            double t = s->sp[i].t; int u = s->sp[i].u;\n"
BY = "            int by = s->marks ? cause(s, t, u) : 0;\n"
PUSH = "    double span = 0;\n"
KICK = """    if (s->marks) {
        int left = 0;
        for (int i = 0; i < s->kicks; i++) if (s->kick[i].t >= s->t) s->kick[left++] = s->kick[i];
        s->kicks = left;
        if (left + k > s->kickroom) {
            s->kickroom = 2 * (left + k); s->kick = realloc(s->kick, sizeof(Spike) * s->kickroom);
        }
        for (int i = 0; i < k; i++) {
            s->kick[s->kicks].t = s->t + off[i]; s->kick[s->kicks++].u = unit[i];
        }
    }
"""
CLEAR = "    free(s->mark); free(s->hit); free(s->tally); free(s->kick);\n"


def _grown() -> list[tuple[str, str]]:
    """grow.py's own edits, with the gate inside its count."""
    body = grow.CODE
    for old, new in (
        (HEAD, CODE + HEAD.replace("double much", "double much, int by")),
        (SKIP, SKIP + GATE),
        (UP, UP + TALLY),
    ):
        if body.count(old) != 1:
            raise RuntimeError(f"grow.py changed, no single place for: {old!r}")
        body = body.replace(old, new)
    call = grow.SPROUT.replace(": s->idle);", ": s->idle, by);")
    out = []
    for old, new in grow.EDITS:
        new = new.replace(grow.CODE, body + SET).replace(grow.SPROUT, call)
        out.append((old, new))
    return out


EDITS = [
    *_grown(),
    (grow.END, CLEAR + grow.END),
    (grow.FIELD, FIELDS + grow.FIELD),
    (SPIKE, SPIKE + BY),
    (LAST, MARK + LAST),
    (PUSH, KICK + PUSH),
]


def install() -> None:
    """From here on this process runs ``FastLive`` on the library that knows growth and causes."""
    split.install(EDITS, "causes")
    fast._lib.grows = True


def use(live: Any, c: Caused, seed: int) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "causes", False):
        raise RuntimeError("call caused.install() before the field is made")
    odds = -1.0 if c.share is None else c.share
    live.lib.sim_causes(
        live.ptr, WHICH.index(c.which), ct.c_double(c.within_ms), ct.c_double(odds),
        ct.c_ulonglong((2 * seed + 1) * 1181783497276652981 % 2**64), int(c.kept),
    )  # fmt: skip


def tally(live: Any) -> np.ndarray:
    """Per connection that appeared (rows as in ``grow.born``): how often its pair was counted
    until then, by who was caused directly: neither, only the target, only the source, both."""
    every = np.zeros((live.m, 4))
    live.lib.sim_tally(live.ptr, every.ctypes.data_as(ct.c_void_p))
    w0 = np.zeros(live.m)
    live.lib.sim_start(live.ptr, w0.ctypes.data_as(ct.c_void_p))
    k = len(live.new)
    return every[-k:][w0[-k:] > 0]
