"""Links that grow (../../assembly-chain/code/grow.py) and give their place back.

There, a unit may get ``most`` new links in its whole life: ``births`` only counts up, and a pair
that met a full unit is never asked again. ``use(live, share, lot)``, after ``grow.use``:

  back    a new link whose weight fell below ``share`` of what it was born with is taken away. Its
          unit has a free place again, and the pair starts to count from zero.
  full    a pair that meets a full unit stays a candidate instead of being struck off, and starts
          to count from zero (``afresh=False``: it keeps its count and waits for a place).
  lot     whenever a link falls below ``share``, one of its unit's new links drawn by lot is taken
          away instead (each link asks once), so that as many places come back, whoever faded.

The field can also keep the use that came without input apart (give.py), or be told by caused.py
which firing the stimulus caused. ``yields``: share of the use during input that does not make a
link harder to push aside. Without ``use``, or with share 0, a life is what grow.py gives
(test_seats.py).

``reopen(live, home, use_tau_ms)`` (experiment 2):

  home        a link that was there from the start fades toward the weight it was born with, from
              above or below, not toward 0; one that grew fades toward 0 as before.
  use_tau_ms  the record of use, with the part that came without input, fades with this constant.
  hold_tau_ms the use goes on slowing the fading, but what of it holds the ground against other
              links fades with this constant (experiment 3).

``touched(live, tick_ms)`` (experiment 4), told by caused.py which firing the stimulus caused:

  while input arrives, a link is strengthened and counted as used only at a firing of its receiver
  that the stimulus caused directly, and born only at such a firing; firing that spread further
  teaches nothing.
  tick_ms     links fade, and their use too, not with time but with their receiver's own clock,
              which moves on by this much at each such firing and stands still otherwise.
              inf: with time, as before.
  spares      a firing does not age the links that had a part in it, only the receiver's others.
  awake       without input, links go on being born from any firing, counted ``idle`` times, as in
              the field without ``touched``. Experiment 4 was meant to be so but ran without it:
              there no link is born at rest (links that are there do go on learning).
  tells       who says that a firing was caused directly (experiment 5). "told": the program, which
              knows the units it poked. "felt": the unit, from what reaches it: the one signal the
              whole field gets (something came in) and, within 10 ms before, a spike from one
              receptor that fired at that signal (../../assembly-chain/code/nerve.py). A share:
              nobody; while input arrives, that share of all firings, drawn by lot, teaches instead.
  again       the weight of a link that is taught again, more than AGAIN_MS after it was last
              taught, goes back to what it was at birth this many times as fast from then on
              (experiment 7). 1: as before.
"""

from __future__ import annotations

import ctypes as ct
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
for _p in ("assembly-chain", "spontaneous-recall", "replay-consolidation"):
    sys.path.append(str(HERE.parents[1] / _p / "code"))

import order  # noqa: E402, F401, I001 -- first: it finds fast.py and src/
import caused  # noqa: E402
import give  # noqa: E402
import grow  # noqa: E402
import keep  # noqa: E402
import nerve  # noqa: E402
import split  # noqa: E402

AGAIN_MS = 60_000.0  # longer than an order is taught, shorter than the rest between two
FIELD = "    int kind;                 /* 0 none"
FIELDS = """    double yields;             /* share of taught use that does not hold the ground */
    double fade_to;            /* a new link below this share of its first weight goes */
    unsigned long long draw; int given_back, refused, afresh, homes; char *asked;
    double hold_tau;           /* the use that holds the ground stops doing so with this */
    int direct, by_now;        /* learn from directly caused firing only (2: births at rest go
                                  on whatever caused the firing); whether this one is */
    double *tick, tick_ms;     /* such firings of a unit since the last fading; NULL: time */
    double *shared;            /* of those, the ones link e had a part in; NULL: all age it */
    double by_lot;             /* > 0: this share of the firings during input teaches instead */
    unsigned long long pick; int teaching[2];
    double again, gap, *taught; /* a link taught anew after gap ms fades again x as fast */
"""
FULL = "    s->spent[e] = 1;\n    if (s->births[u] >= s->most) return;\n"
STAYS = """    if (s->births[u] >= s->most) { s->refused++; s->spent[e] = s->fade_to <= 0;
        if (s->afresh) s->count[e] = 0;
        return;
    }
    s->spent[e] = 1;
"""
CODE = """
static void leave(Sim *s, int e) {
    s->births[s->dst[e]]--; s->given_back++;
    s->w[e] = s->w0[e] = s->use[e] = s->count[e] = 0; s->spent[e] = 0; s->asked[e] = 0;
    if (s->own) s->own[e] = 0;
    if (s->taught) { s->taught[e] = 0; s->fadex[e] = 1.0; }
}
static void give_back(Sim *s) {
    for (int e = s->old; e < s->m; e++) {
        if (s->w0[e] == 0 || s->asked[e] || s->w[e] >= s->fade_to * s->newborn) continue;
        int gone = e;
        if (s->draw) {
            int u = s->dst[e], k;
            s->draw = s->draw * 6364136223846793005ULL + 1442695040888963407ULL;
            k = (int)((s->draw >> 33) % s->births[u]);
            for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) {
                int o = s->in_idx[j];
                if (o >= s->old && s->w0[o] > 0 && k-- == 0) { gone = o; break; }
            }
            s->asked[e] = 1;
        }
        leave(s, gone);
    }
}
void sim_seats(Sim *s, double share, unsigned long long draw, int afresh, double yields) {
    s->yields = yields; s->afresh = afresh; s->fade_to = share; s->draw = draw;
}
void sim_reopen(Sim *s, int homes, double use_tau, double hold_tau) {
    s->homes = homes; s->use_tau = use_tau; s->hold_tau = hold_tau;
}
void sim_seen(const Sim *s, int *births, int *two) {
    memcpy(births, s->births, 4 * s->n); two[0] = s->given_back; two[1] = s->refused;
}
"""
CODE += """void sim_touched(Sim *s, double tick_ms, int spares, int awake) {
    s->direct = 1 + awake; s->tick_ms = tick_ms;
    if (isfinite(tick_ms)) s->tick = calloc(s->n, 8);
    if (isfinite(tick_ms) && spares) s->shared = calloc(s->m, 8);
}
void sim_again(Sim *s, double again, double gap) {
    s->again = again; s->gap = gap; s->taught = calloc(s->m, 8);
}
void sim_by_lot(Sim *s, double share, unsigned long long pick) {
    s->by_lot = share;
    s->pick = pick;
}
void sim_teaching(const Sim *s, int *two) { memcpy(two, s->teaching, 2 * sizeof(int)); }
/* how far link e has aged since the last fading */
static double aged(const Sim *s, int e) {
    if (!s->tick) return s->since_fade;
    return (s->tick[s->dst[e]] - (s->shared ? s->shared[e] : 0)) * s->tick_ms;
}
void sim_held(const Sim *s, double *out) {
    for (int e = 0; e < s->m; e++) out[e] = s->use[e] - (s->own ? s->own[e] : 0);
}
"""
RUN = "/* counts: n spikes per unit over the run."
ROOM = "s->births = calloc(n, 4);"
FADED = "                if (isfinite(s->refill)) refill(s);\n"
KEPT = " if (s->own) s->own[e] += used * part * (busy ? s->yields : 1);"

# how a weight and a use fade, in fast.c, and what comes instead
FADES = "if (isfinite(s->tau)) s->w[e] *= exp(-s->since_fade * s->fadex[e]"
FADES += " / (s->tau * (1.0 + s->hold * s->use[e])));"
HOMES = """if (s->homes && isfinite(s->tau)) {
                        double home = e < s->old ? s->w0[e] : 0;
                        s->w[e] = home + (s->w[e] - home) * exp(-aged(s, e) * s->fadex[e]
                                  / (s->tau * (1.0 + s->hold * s->use[e])));
                    } else """
SKIPS = "if (was == 0 && !isfinite(s->use_tau)) continue;"
FORGETS = "if (isfinite(s->use_tau)) s->use[e] *= exp(-s->since_fade / s->use_tau);"
BOTH = """if (isfinite(s->use_tau)) {
                        double left = exp(-aged(s, e) / s->use_tau);
                        s->use[e] *= left; if (s->own) s->own[e] *= left;
                    }
                    if (s->own && s->hold_tau > 0)
                        s->own[e] = s->use[e] - (s->use[e] - s->own[e])
                                    * exp(-aged(s, e) / s->hold_tau);"""


# what a firing teaches, and the clock of the unit that fired
MUCH = "double much = busy ? 1.0 : s->idle * s->grow[e], was = s->w[e], part = 1.0;"
ONLY = """if (s->direct && busy && !s->by_now) continue;
        if (s->shared && busy) s->shared[e] += 1.0;
        if (s->taught && busy) {
            if (s->taught[e] > 0 && t - s->taught[e] > s->gap) s->fadex[e] *= s->again;
            s->taught[e] = t;
        }
        """
LEARNS = "            if (learn && s->kind == 2) learn_use("
TOLD = """            s->by_now = by;
            if (s->direct && s->t <= s->busy_until) { s->teaching[0]++; s->teaching[1] += by > 0; }
            if (s->tick && learn && by && s->t <= s->busy_until) s->tick[u] += 1.0;
"""
# caused.py's gate on births holds at rest too, where no firing is direct; ``awake`` lifts it there
GATE = "if (s->marks && !counts_(s, v, by)) continue;"
AWAKE = "if (s->marks && !(s->direct == 2 && s->t > s->busy_until) && !counts_(s, v, by)) continue;"
SLOWS = "for (int u = 0; u < s->n; u++) s->rate[u] *= exp(-s->since_fade / RATE_TAU_MS);"
# which firing teaches, when it is drawn by lot; what a receptor was poked by stays as it is
WHY = caused.BY.replace("int by =", "int why =")
WHY += """            int by = why;
            if (s->by_lot > 0 && s->t <= s->busy_until) {
                s->pick = s->pick * 6364136223846793005ULL + 1442695040888963407ULL;
                by = (s->pick >> 33) < s->by_lot * 2147483648.0 ? 2 : 0;
            }
"""
BY_WHY = caused.MARK.replace("= by", "= why").replace("by == 1", "why == 1")
CLEARS = "\n                if (s->tick) memset(s->tick, 0, 8 * s->n);"
CLEARS += "\n                if (s->shared) memset(s->shared, 0, 8 * s->m);"


def install() -> None:
    """The library of replay-consolidation's give.py, with places that can come back."""
    edits, plain = [], grow.EDITS
    grow.EDITS = nerve._edits()  # keep.edits() builds on whatever stands there
    try:
        base = keep.edits()
    finally:
        grow.EDITS = plain
    for old, new in base:
        new = new.replace(FULL, STAYS).replace(ROOM, ROOM + " s->asked = calloc(all, 1);")
        edits.append((old, new.replace(RUN, CODE + give.START + RUN) if old == RUN else new))
    awake = SKIPS.replace("was == 0", "was == 0 && !s->homes")
    if sum(n.count(SKIPS) for _, n in edits) != 1:
        raise RuntimeError("keep.py changed")
    edits = [(o, n.replace(SKIPS, awake)) for o, n in edits]
    if sum(n.count(STAYS) + n.count("s->asked = calloc") for _, n in edits) != 2:
        raise RuntimeError("grow.py changed")
    if sum(n.count(caused.BY) + n.count(caused.MARK) for _, n in edits) != 2:
        raise RuntimeError("caused.py changed")
    edits = [(o, n.replace(caused.BY, WHY).replace(caused.MARK, BY_WHY)) for o, n in edits]
    if sum(n.count(GATE) for _, n in edits) != 1:
        raise RuntimeError("caused.py changed")
    edits = [(o, n.replace(GATE, AWAKE)) for o, n in edits]
    edits += [
        (FIELD, FIELDS + give.OWN + FIELD),
        (give.COUNT, give.COUNT + KEPT),
        (give.SHARE, give.SHARE.replace("s->use[e]", give.HELD)),
        (give.GIVE, give.GIVE.replace("s->use[e]", give.HELD)),
        (FADED, "                if (s->fade_to > 0) give_back(s);\n" + FADED),
        (FADES, HOMES + FADES),
        (FORGETS, BOTH),
        (MUCH, ONLY + MUCH),
        (LEARNS, TOLD + LEARNS),
        (SLOWS, SLOWS + CLEARS),
        (
            grow.END,
            "    free(s->asked); free(s->own); free(s->tick); free(s->shared); free(s->taught);\n"
            + grow.END,
        ),
    ]
    split.install(edits, "seats")
    lib = split.fast._lib
    lib.hears = lib.grows = lib.logs_spikes = lib.keeps_apart = lib.causes = True


def use(
    live: Any, share: float, lot: bool, seed: int, afresh: bool = True, yields: float = 0.0
) -> None:
    """Call after ``grow.use`` and before the field runs."""
    if not getattr(live.lib, "seats", False):
        raise RuntimeError("call seats.install() before the field is made")
    draw = (2 * seed + 1) * 1181783497276652981 % 2**64 if lot else 0
    live.lib.sim_seats(
        live.ptr, ct.c_double(share), ct.c_ulonglong(draw), int(afresh), ct.c_double(yields)
    )


def reopen(live: Any, home: bool, use_tau_ms: float, hold_tau_ms: float = math.inf) -> None:
    """Call after ``use`` and before the field runs."""
    if math.isfinite(hold_tau_ms) and not home:
        raise ValueError("hold_tau_ms is only looked after together with home")
    held = hold_tau_ms if math.isfinite(hold_tau_ms) else 0.0  # 0: it does not fade by itself
    live.homes = home
    live.lib.sim_reopen(live.ptr, int(home), ct.c_double(use_tau_ms), ct.c_double(held))


def touched(
    live: Any,
    tick_ms: float,
    seed: int,
    spares: bool = False,
    awake: bool = False,
    tells: str | float = "told",
    again: float = 1.0,
) -> None:
    """Call after ``reopen`` and before the field runs."""
    if math.isfinite(tick_ms) and not live.homes:
        raise ValueError("a unit's own clock is only looked after together with home")
    caused.use(live, caused.Caused("target", kept=True), seed)
    live.lib.sim_touched(live.ptr, ct.c_double(tick_ms), int(spares), int(awake))
    if again != 1:
        live.lib.sim_again(live.ptr, ct.c_double(again), ct.c_double(AGAIN_MS))
    if tells == "felt":
        n = nerve.Nerve()
        live.lib.sim_nerves(
            live.ptr, n.receptors, 1, ct.c_double(n.open_ms), ct.c_double(0.0), n.lines
        )
    elif tells != "told":
        pick = (2 * seed + 1) * 2862933555777941757 % 2**64
        live.lib.sim_by_lot(live.ptr, ct.c_double(float(tells)), ct.c_ulonglong(pick))


def teaching(live: Any) -> float:
    """Share of all firings while input arrived that taught, so far."""
    two = np.zeros(2, np.int32)
    live.lib.sim_teaching(live.ptr, two.ctypes.data_as(ct.c_void_p))
    return float(two[1] / max(two[0], 1))


def seen(live: Any) -> tuple[np.ndarray, int, int]:
    """Places taken per unit, places given back so far, and times a pair met a full unit."""
    births, two = np.zeros(live.n, np.int32), np.zeros(2, np.int32)
    live.lib.sim_seen(live.ptr, *(x.ctypes.data_as(ct.c_void_p) for x in (births, two)))
    return births, int(two[0]), int(two[1])


def held(live: Any) -> np.ndarray:
    """Per link: the use that still holds the ground against other links."""
    out = np.zeros(live.m)
    live.lib.sim_held(live.ptr, out.ctypes.data_as(ct.c_void_p))
    return out[live.pick]
