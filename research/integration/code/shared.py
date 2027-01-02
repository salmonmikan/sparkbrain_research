"""One field with what replay-consolidation's and rule-reversal's fields each had.

From surprise-birth and rule-reversal (grow.c, links.c): units are born and die while the field
runs, and a born unit can speak later or quiet a place. Added here, as in assembly-chain's
grow.py and replay-consolidation's give.py:

  growth   between the field's own units a link appears where two keep firing one after the
           other (at most 8 new ones per unit); from then on it learns and fades like the rest
  counted  how strongly the field's own firing without input counts as use, for fading only:
           what a link gives way when its target's total is reached leaves that part out

The field, its rule (WIDE) and its inhibition (2.0) are the replay family's; how fast a born
unit's links fade is rule-reversal's. With no unit born it fires spike for spike like the
replay family's field (test_integration.py).
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from families import births, keep, life, turn

order, chain = keep.order, keep.grow
PHYSICS = order.FieldPhysics(inhibition=keep.INHIBITION)
_wide = keep.recall.grown.WIDE  # of the experiments' UseRule; here as the runtime's
RULE = births.UseRule(
    **{k: getattr(_wide, k) for k in ("eta", "window_ms", "cap", "tau_ms", "hold", "idle")},
    input_tail_ms=_wide.input_tail_ms,
)
GROWTH = keep.recall.grown.GROWTH["grow"]
SPARKS_SLOWER = 1.0 / turn.RULE.forget  # rule-reversal: every link of its field fades this
# many times slower than the replay family's. Here it holds for the born units' links only.
COUNTED = 0.1  # replay-consolidation, experiments 4 to 6: "f10"

FIELDS = """    double idle_use, *own;          /* own: use that came without input */
    double reach, need, newborn, *count, *far; int most, *births; char *can, *spent;
    int homes, back, whole, meek; double use_tau;  /* reopen; 0: the record of use never fades */
    double lasts; int enough;               /* lasting; 0: fades by use like other links */
    double calm, alert, pace;               /* 0: born units go on by themselves at any time */
    /* only to be fast, see FAST: one push on all at once; what 50 ms leave of a link */
    double all_t, all_cur; long all_c; char *all_on;
    double *kept_use, *kept_tau, *kept;
    double race, spoke, spoke_before;  /* race; 0: nobody waits */
    double *full, *ready, *since, *shy, *said;
"""
SPROUT = """
/* What ``ms`` of time does to one link. With ``homes`` a link that was there from the start goes
 * back to the weight it was born with, from above or below, and not to 0. */
static double leaves(const Sim *s, int e, double ms, double tau) {
    if (s->lasts > 0 && s->src[e] >= s->n0 && s->w[e] > 0) {
        double times = 1.0 + s->use[e];
        if (times > s->enough) times = s->enough;
        return exp(-ms * s->enough / (s->lasts * times));
    }
    return exp(-ms / (tau * (1.0 + s->hold * s->use[e])));
}
static void worn(Sim *s, int e, double ms, double tau) {
    double home = s->homes && e < s->m0 ? s->w0[e] : 0, left;
    if (ms != 50.0) left = leaves(s, e, ms, tau);
    else {
        /* the sign: a born unit's links that quiet don't last as its others do */
        double as = s->w[e] > 0 ? tau : -tau;
        if (s->kept_tau[e] != as || s->kept_use[e] != s->use[e]) {
            s->kept_tau[e] = as; s->kept_use[e] = s->use[e]; s->kept[e] = leaves(s, e, ms, tau);
        }
        left = s->kept[e];
    }
    if (home != 0) s->w[e] = home + (s->w[e] - home) * left; else s->w[e] *= left;
    if (s->use_tau > 0 && s->src[e] < s->n0 && s->dst[e] < s->n0) {
        double kept = exp(-ms / s->use_tau); s->use[e] *= kept; s->own[e] *= kept;
    }
}
/* a grown link that is down to 1% goes, and its unit has room for another */
static void leave(Sim *s) {
    for (int e = s->m0; e < s->m; e++) {
        int v = s->src[e], u = s->dst[e];
        if (v < 0 || v >= s->n0 || u >= s->n0 || s->w[e] >= 0.01 * s->w0[e]) continue;
        drop(&s->out[v], e); drop(&s->in[u], e);
        s->births[u]--; s->spent[v * s->n0 + u] = 0; s->count[v * s->n0 + u] = 0;
        s->src[e] = -1; s->w[e] = s->w0[e] = 0;
    }
}
void sim_reopen(Sim *s, int homes, double use_tau, int back) {
    s->homes = homes; s->use_tau = use_tau; s->back = back;
}
/* The rate a born unit's own threshold regulation aims at. */
void sim_pace(Sim *s, double hz) { s->pace = hz; }
/* A born unit fades as a whole: its links in stay, and it goes when its links out are gone. */
void sim_whole(Sim *s, int on) { s->whole = on; }
/* Within ``ms`` of the last input born units answer what they hear and nothing else: no noise of
 * their own, a threshold of at least ``alert``, and it doesn't move. After that they are like the
 * field's own units again. */
void sim_calm(Sim *s, double ms, double alert) { s->calm = ms; s->alert = alert; }
/* A born unit quiets others only while it answers (CALM), not when it fires by itself. */
void sim_meek(Sim *s, int on) { s->meek = on; }
/* A born unit that answers (CALM) and has heard only a part of its places waits ``ms`` times the
 * part that is missing. It speaks at once when the rest comes, and not at all if another born
 * unit spoke since; what it says arrives when it would have without the wait, if it still can. */
void sim_race(Sim *s, double ms) { s->race = ms; }
/* How many times its threshold unit ``u`` gets when all its places come. 0: it never waits. */
void sim_full(Sim *s, int u, double times) { s->full[u] = times; s->ready[u] = 0; }
/* Unit ``u`` waits so much longer before it speaks, all its places there or not, and for that long
 * it is silent only if one spoke that listens to the same places, or to some of them only. */
void sim_shy(Sim *s, int u, double ms) { s->shy[u] = ms; }
static int within(const Sim *s, int u, int v) {
    for (int i = 0; i < s->in[u].n; i++) {
        int a = s->in[u].e[i], j = 0;
        if (s->src[a] < 0 || s->src[a] >= s->n0) continue;
        while (j < s->in[v].n && s->src[s->in[v].e[j]] != s->src[a]) j++;
        if (j == s->in[v].n) return 0;
    }
    return 1;
}
static int beaten(const Sim *s, int u, double since, double t) {
    for (int v = s->n0; v < s->n; v++)
        if (v != u && s->said[v] >= since && s->said[v] < t - 0.5
            && (within(s, u, v) || within(s, v, u))) return 1;
    return 0;
}
static int waits(Sim *s, int u, double t, double thr, double *waited) {
    double miss = s->full[u] > 0 ? 1.0 - s->pot[u] / (thr * s->full[u]) : 0;
    double ms = (miss > SLACK ? s->race * miss : 0) + s->shy[u];
    if (s->ready[u] > 0 && t > s->ready[u] + 1.0) s->ready[u] = 0;
    if (s->ready[u] > 0) {
        if (t < s->ready[u] && ms > 0) return 1;
        double since = s->since[u] - 3.0;
        *waited = t - s->since[u]; s->ready[u] = 0;
        double to = t - 0.5 - s->shy[u];
        if (ms > s->shy[u] && ((s->spoke >= since && s->spoke < to)
                               || (s->spoke_before >= since && s->spoke_before < to))) {
            s->pot[u] = 0; return 1;
        }
        if (s->shy[u] > 0 && beaten(s, u, since, t)) {
            s->pot[u] = 0; return 1;
        }
    } else {
        if (s->pot[u] + 1e-12 < thr) return 1;
        if (ms > 0) {
            s->since[u] = t; s->ready[u] = t + ms; push(s, s->ready[u], u, 0.0, INNER);
            return 1;
        }
    }
    if (t > s->spoke + 0.5) { s->spoke_before = s->spoke; s->spoke = t; }
    s->said[u] = t;
    return 0;
}
/* A born unit's links fade by how often what it says came true (sim_hit): ``enough`` times, its
 * birth being the first, and they have the time constant ``lasts``; fewer, as much less. Until it
 * goes it speaks as loud as on its first day. */
void sim_lasting(Sim *s, double lasts, int enough) {
    s->lasts = lasts; s->enough = enough; memset(s->kept_tau, 0, 8 * s->cap_m);
}
/* v keeps firing just before u: a link of the field's own appears. The lists keep the order the
 * replay family's field has: old links, then new ones by source and target, then born units'. */
static int after(const Sim *s, int a, int b) {
    int x = a < s->m0 ? 0 : s->src[a] < s->n0 && s->dst[a] < s->n0 ? 1 : 2;
    int y = b < s->m0 ? 0 : s->src[b] < s->n0 && s->dst[b] < s->n0 ? 1 : 2;
    if (x != y) return x > y;
    if (x != 1) return 0;
    return s->src[a] != s->src[b] ? s->src[a] > s->src[b] : s->dst[a] > s->dst[b];
}
static void put(Sim *s, List *l, int e) {
    add(l, e);
    for (int j = l->n - 1; j > 0 && after(s, l->e[j - 1], e); j--) {
        l->e[j] = l->e[j - 1]; l->e[j - 1] = e;
    }
}
static void sprout(Sim *s, double t, int u, double much) {
    int n = s->n0;
    for (int v = 0; v < n; v++) {
        double l = s->last[v];
        if (v == u || !(t - s->reach <= l && l < t)) continue;
        int on = v * n + u, back = u * n + v;
        if (s->can[back]) s->count[back] -= much;
        if (!s->can[on]) continue;
        s->count[on] += much;
        if (s->count[on] < s->need || s->spent[on]) continue;
        s->spent[on] = 1;
        if (s->births[u] >= s->most) continue;
        int e = s->m0;
        while (e < s->m && s->src[e] >= 0) e++;
        if (e == s->cap_m) continue;
        if (e == s->m) s->m++;
        s->births[u]++;
        s->src[e] = v; s->dst[e] = u; s->w[e] = s->w0[e] = s->newborn; s->delay[e] = s->far[on];
        s->use[e] = s->own[e] = 0; s->born[e] = 0;
        put(s, &s->out[v], e); put(s, &s->in[u], e);
    }
}
void sim_growth(Sim *s, const char *can, const double *far, double reach, double need, int most,
                double newborn) {
    size_t k = (size_t)s->n0 * s->n0;
    s->can = dup(can, k, k); s->far = dup(far, 8 * k, 8 * k);
    s->count = calloc(k, 8); s->spent = calloc(k, 1); s->births = calloc(s->n0, 4);
    s->reach = reach; s->need = need; s->most = most; s->newborn = newborn;
}
/* from now on the field's own firing without input counts as this much use */
void sim_counted(Sim *s, double much) { s->idle_use = much; }
/* what this long without any firing leaves: every link only fades, and so does what was counted
 * towards new ones, as in sim_step */
void sim_wither(Sim *s, double ms) {
    if (!isfinite(s->tau)) return;
    double by = exp(-ms / s->tau);
    if (s->count) for (int i = 0; i < s->n0 * s->n0; i++) s->count[i] *= by;
    for (int u = 0; u < s->n; u++)
        for (int j = 0; j < s->in[u].n && !((s->by_hit || s->whole) && s->apart[u]); j++) {
            int e = s->in[u].e[j];
            double tau = s->apart[s->src[e]] ? s->tau * s->slower : s->tau;
            /* a fading record of use takes its protection along: 50 ms at a time, as in sim_step */
            double step = s->use_tau > 0 ? 50.0 : ms;
            for (double gone = 0; gone < ms; gone += step)
                worn(s, e, step < ms - gone ? step : ms - gone, tau);
        }
}
void sim_counts(const Sim *s, double *to) { memcpy(to, s->count, 8 * (size_t)s->n0 * s->n0); }
void sim_no_growth(Sim *s) { memset(s->can, 0, (size_t)s->n0 * s->n0); }
void sim_grown(const Sim *s, double *use, double *own, double *w0, double *delay) {
    memcpy(use, s->use, 8 * s->cap_m); memcpy(own, s->own, 8 * s->cap_m);
    memcpy(w0, s->w0, 8 * s->cap_m); memcpy(delay, s->delay, 8 * s->cap_m);
}
"""
HELD = "(s->use[e] - s->own[e])"
EDITS = [  # (what is there, how often, what stands there now)
    ("    Spike *sp; int spn, spcap;\n} Sim;", 1,
     "    Spike *sp; int spn, spcap;\n" + FIELDS + "} Sim;\n"
     "#define CALM(s, u) ((u) >= (s)->n0 && (s)->calm > 0 \\\n"
     "                    && (s)->t <= (s)->busy_until + (s)->calm)\n"
     "#define SLACK 0.08  /* so small a part missing is none: what came first has faded a bit */\n"
     "static int waits(Sim *s, int u, double t, double thr, double *waited);"),
    ("s->homeo[s->nk_unit[j]])", 1, "s->homeo[s->nk_unit[j]] && !CALM(s, s->nk_unit[j]))"),
    ("            if (!s->homeo[u]) continue;", 1,
     "            if (!s->homeo[u] || CALM(s, u)) continue;"),
    ("s->h_eta * (r - s->h_target)", 1,
     "s->h_eta * (r - (u >= s->n0 && s->pace > 0 ? s->pace : s->h_target))"),
    ("double thr = s->base[u] + (s->adapt", 1,
     "double thr = (CALM(s, u) && s->base[u] < s->alert ? s->alert : s->base[u]) + (s->adapt"),
    ("s->use = calloc(cap_m, 8);", 1,
     "s->use = calloc(cap_m, 8); s->own = calloc(cap_m, 8);\n"
     "    s->all_t = INFINITY; s->all_on = calloc(cap_n, 1);\n"
     "    s->kept_use = calloc(cap_m, 8); s->kept_tau = calloc(cap_m, 8);"
     " s->kept = calloc(cap_m, 8);\n"
     "    s->full = calloc(cap_n, 8); s->ready = calloc(cap_n, 8); s->since = calloc(cap_n, 8);\n"
     "    s->shy = calloc(cap_n, 8); s->said = calloc(cap_n, 8);\n"
     "    s->spoke = s->spoke_before = -1e9;"),
    ("D(use, 8*m);", 1, "D(use, 8*m); D(own, 8*m); D(all_on, n);\n"
     "    D(kept_use, 8*m); D(kept_tau, 8*m); D(kept, 8*m);\n"
     "    D(full, 8*n); D(ready, 8*n); D(since, 8*n); D(shy, 8*n); D(said, 8*n);\n"
     "    if (o->count) {\n        size_t k = (size_t)o->n0 * o->n0;\n"
     "        D(count, 8*k); D(far, 8*k); D(can, k); D(spent, k);\n"
     "        D(births, 4*(size_t)o->n0);\n    }"),
    ("s->use, s->out, s->in, s->q, s->sp, s};", 1,
     "s->use, s->own, s->all_on, s->full, s->ready, s->since, s->shy, s->said,"
     " s->kept_use, s->kept_tau, s->kept, s->count, s->far, s->can, s->spent, s->births,"
     " s->out, s->in, s->q, s->sp, s};"),
    ("s->use[e] = 0; s->born[e] = 1;", 3, "s->use[e] = s->own[e] = 0; s->born[e] = 1;"),
    ("s->w[e] = x < c ? x : c; s->use[e] += much; changed = 1;", 1,
     "s->w[e] = x < c ? x : c; changed = 1;\n"
     "        if (s->t <= s->busy_until) s->use[e] += 1.0;\n"
     "        else { s->use[e] += s->idle_use; s->own[e] += s->idle_use; }"),
    ("share += s->w[e] / (1.0 + s->hold * s->use[e]);", 1,
     f"share += s->w[e] / (1.0 + s->hold * {HELD});"),
    ("double part = s->w[e] / (1.0 + s->hold * s->use[e]), give", 1,
     f"double part = s->w[e] / (1.0 + s->hold * {HELD}), give"),
    ("/* One ms. Spikes go to t, u and own:", 1,
     SPROUT + "\n/* One ms. Spikes go to t, u and own:"),
    ("        s->last[s->sp[i].u] = s->sp[i].t;\n", 1,
     "        if (s->learn && s->count && s->sp[i].u < s->n0)\n"
     "            sprout(s, s->sp[i].t, s->sp[i].u, s->t <= s->busy_until ? 1.0 : s->idle);\n"
     "        s->last[s->sp[i].u] = s->sp[i].t;\n"),
    ("s->w[e] *= exp(-s->since_fade / (tau * (1.0 + s->hold * s->use[e])));", 1,
     "worn(s, e, s->since_fade, tau);"),
    ("!(s->by_hit && s->apart[u])", 1, "!((s->by_hit || s->whole) && s->apart[u])"),
    ("            push(s, t + s->delay[e], s->dst[e], s->w[e], INNER);", 1,
     "            if (s->meek && u >= s->n0 && s->w[e] < 0 && !CALM(s, u)) continue;\n"
     "            push(s, t + (s->delay[e] > waited ? s->delay[e] - waited : 0.0), s->dst[e],\n"
     "                 s->lasts > 0 && u >= s->n0 ? s->w0[e] : s->w[e], INNER);"),
    ("            s->since_fade = 0;\n", 1,
     "            if (s->count && isfinite(s->tau)) {\n"
     "                double by = exp(-s->since_fade / s->tau);\n"
     "                for (int i = 0; i < s->n0 * s->n0; i++) s->count[i] *= by;\n            }\n"
     "            if (s->back) leave(s);\n            s->since_fade = 0;\n"),
    # From here on the same numbers, only faster. What all units are pushed down by together is
    # kept as one thing and not as an event for each; it is there again when its time comes.
    ("        for (int u = 0; u < s->n; u++)"
     " if (s->alive[u]) push(s, end + 1.0, u, c, INHIBIT);", 1,
     "        s->all_t = end + 1.0; s->all_cur = c; s->all_c = ++s->counter;\n"
     "        memcpy(s->all_on, s->alive, s->n);"),
    ("    while (s->qn && s->q[0].t <= end) {\n        double t = s->q[0].t; int k = 0;", 1,
     "    while ((s->qn && s->q[0].t <= end) || s->all_t <= end) {\n"
     "        double t = s->qn && s->q[0].t < s->all_t ? s->q[0].t : s->all_t; int k = 0;\n"
     "        if (t == s->all_t) {\n"
     "            if (gcap < s->cap_n) { gcap = s->cap_n; g = realloc(g, sizeof(Ev) * gcap); }\n"
     "            for (int u = 0; u < s->n; u++) if (s->all_on[u]) {\n"
     "                Ev e = {t, s->all_c, u, INHIBIT, s->all_cur}; g[k++] = e;\n"
     "            }\n"
     "            s->all_t = INFINITY;\n        }"),
    ("    s->alive[u] = 0;\n", 1,
     "    s->alive[u] = s->all_on[u] = 0;\n"
     "    s->full[u] = s->ready[u] = s->shy[u] = s->said[u] = 0;\n"),
    ("        if (s->pot[u] + 1e-12 < thr) continue;\n", 1,
     "        double waited = 0;\n"
     "        if (s->race > 0 && CALM(s, u)) {\n"
     "            if (waits(s, u, t, thr, &waited)) continue;\n"
     "        } else if (s->pot[u] + 1e-12 < thr) continue;\n"),
    ("    qsort(g, k, sizeof(Ev), by_target);\n", 1,
     "    int i = 1;\n    while (i < k && by_target(&g[i - 1], &g[i]) <= 0) i++;\n"
     "    if (i < k) qsort(g, k, sizeof(Ev), by_target);\n"
     "    double el0 = 0, fade0 = 0, f = 0, tired = 0; /* many were last reached together */\n"),
    ("            double f = exp(-el / s->fade[u]);\n", 1,
     "            if (el != el0 || s->fade[u] != fade0) {\n"
     "                el0 = el; fade0 = s->fade[u];\n"
     "                f = exp(-el / fade0); tired = exp(-el / s->fat_tau);\n            }\n"),
    ("s->adapt[u] *= exp(-el / s->fat_tau);", 1, "s->adapt[u] *= tired;"),
]  # fmt: skip


def _source() -> Path:
    """rule-reversal's library with EDITS, in the temp folder, named after what it holds."""
    text = births.SOURCE.read_text()
    for old, times, new in EDITS:
        if text.count(old) != times:
            raise RuntimeError(f"grow.c or links.c changed: {old!r} is there {text.count(old)}x")
        text = text.replace(old, new)
    path = Path(tempfile.gettempdir()) / (
        f"sparkbrain-shared-{hashlib.sha256(text.encode()).hexdigest()[:16]}.c"
    )
    if not path.exists():
        part = path.with_suffix(f".{os.getpid()}")
        part.write_text(text)
        part.replace(path)
    return path


SOURCE = _source()
_p = ct.c_void_p


def lib() -> Any:
    """From here on this process runs every field of the births family on the shared library.
    (rule-reversal's own fields still do what they did: no growth, but see ``counted``.)"""
    if births.SOURCE != SOURCE:
        births.SOURCE, births._lib = SOURCE, None
    return births.lib()


class Shared(births.Growing):
    """``Growing`` in the replay family's field, with links that grow."""

    def __init__(self, noise_seed: int, total_ms: int, learn: Any = RULE,
                 topology_seed: int = 41) -> None:  # fmt: skip
        lib()
        super().__init__(noise_seed, total_ms, learn, PHYSICS, topology_seed)
        n = self.n
        s = self.state()
        there = np.zeros((n, n), bool)
        there[s["src"][: self.m], s["dst"][: self.m]] = True
        can = self.excitatory[:, None] & ~there & ~np.eye(n, dtype=bool)
        at = np.indices((n, n)).reshape(2, -1).T
        far = chain.delays(at)
        g, d = GROWTH, ct.c_double
        self.can = can.astype(np.int8).ravel()
        self.lib.sim_growth(self.ptr, self.can.ctypes.data_as(_p), far.ctypes.data_as(_p),
                            d(g.reach_ms), d(g.need), g.most, d(g.weight))  # fmt: skip
        self.slower(SPARKS_SLOWER)
        self.counted(0.0)

    def counted(self, much: float) -> None:
        """The field's own firing without input counts as this much use, for fading only."""
        self.lib.sim_counted(self.ptr, ct.c_double(much))

    def no_growth(self) -> None:
        """From here on no link appears between the field's own units."""
        self.lib.sim_no_growth(self.ptr)

    def reopen(self, home: bool, use_tau_ms: float, back: bool) -> None:
        """Links that were there from the start fade toward the weight they were born with, and
        the record of use of the field's own links fades with this constant (0: never).
        ``back``: a grown link that has faded to 1% leaves its place to another."""
        self.lib.sim_reopen(self.ptr, int(home), ct.c_double(use_tau_ms), int(back))

    def calm(self, ms: float, alert: float) -> None:
        """Until ``ms`` after the last input born units only answer: no noise of their own, and a
        threshold of at least ``alert`` that stays where it is. 0: never."""
        self.lib.sim_calm(self.ptr, ct.c_double(ms), ct.c_double(alert))

    def meek(self, on: bool) -> None:
        """Born units quiet others only until ``calm`` ms after an input, when they answer it."""
        self.lib.sim_meek(self.ptr, int(on))

    def race(self, ms: float) -> None:
        """A born unit that answers and has heard only a part of its places (see ``full``) waits
        ``ms`` times the missing part, and is silent if another one spoke meanwhile. 0: never."""
        self.lib.sim_race(self.ptr, ct.c_double(ms))

    def full(self, unit: int, times: float) -> None:
        """All its places together bring this unit so many times its threshold."""
        self.lib.sim_full(self.ptr, unit, ct.c_double(times))

    def shy(self, unit: int, ms: float) -> None:
        """This unit waits ``ms`` before it speaks, and is silent if one spoke meanwhile that
        listens to the same places, or to some of them only (only with ``race``)."""
        self.lib.sim_shy(self.ptr, unit, ct.c_double(ms))

    def lasting(self, ms: float, enough: int) -> None:
        """A born unit whose word has come true ``enough`` times lives ``ms`` from the last time
        on (fewer times: as much shorter), and is as loud as ever until then. 0: as before."""
        self.lib.sim_lasting(self.ptr, ct.c_double(ms / np.log(1 / turn.OWN.die)), enough)

    def pace(self, hz: float) -> None:
        """The rate a born unit's own threshold regulation aims at. 0: the field's."""
        self.lib.sim_pace(self.ptr, ct.c_double(hz))

    def whole(self, on: bool) -> None:
        """What a born unit listens to doesn't fade while it lives, as with births' ``keep``
        by hits. Otherwise its links in fade four times faster than those out."""
        self.lib.sim_whole(self.ptr, int(on))

    def wither(self, ms: int) -> None:
        """The links, and what was counted towards new ones, fade as in this long without any
        firing; the clock stays."""
        self.lib.sim_wither(self.ptr, ct.c_double(ms))

    def counts(self) -> np.ndarray:
        """Per source and target: how far a new link of the field's own is on its way."""
        x = np.zeros((self.n, self.n))
        self.lib.sim_counts(self.ptr, x.ctypes.data_as(_p))
        return x

    def frozen(self, noise_seed: int, ms: int) -> Any:
        twin = super().frozen(noise_seed, ms)
        twin.__class__ = Shared
        return twin

    def more(self) -> dict[str, np.ndarray]:
        """``state`` and per link: use that came without input, full strength, delay."""
        s = self.state()
        x = [np.zeros(len(s["w"])) for _ in range(4)]
        self.lib.sim_grown(self.ptr, *(a.ctypes.data_as(_p) for a in x))
        return s | dict(zip(("use", "own", "w0", "delay"), x, strict=True))

    def learned(self) -> tuple[dict[tuple[int, int], float], np.ndarray]:
        """As keep.learned: the old links' weights, and (source, target, weight, delay) of the
        field's own new ones. Born units and their links are not in it."""
        s, m = self.more(), self.m
        ends = zip(s["src"][:m].tolist(), s["dst"][:m].tolist(), s["w"][:m], strict=True)
        old = {(a, b): w for (a, b, w), e in zip(ends, self.exc, strict=True) if e}
        k = m + np.flatnonzero(
            (s["src"][m:] >= 0)
            & (s["src"][m:] < self.n)
            & (s["dst"][m:] < self.n)
            & (s["w0"][m:] > 0)
        )
        k = k[np.lexsort((s["dst"][k], s["src"][k]))]
        return old, np.column_stack([s["src"][k], s["dst"][k], s["w"][k], s["delay"][k]])


def in_shared(make: Any, *args: Any) -> Any:
    """Make a life of the births family (life.py, turn.py, hush.py) in the shared field."""
    was = life.Growing, turn.RULE
    life.Growing, turn.RULE = Shared, RULE
    try:
        return make(*args)
    finally:
        life.Growing, turn.RULE = was


__all__ = ["COUNTED", "GROWTH", "PHYSICS", "RULE", "Shared", "in_shared", "lib"]
