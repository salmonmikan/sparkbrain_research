"""New connections appear between units that keep firing one after the other.

The use-dependent rule (fast.c, theme use-dependent-forgetting) only changes connections that
are there from the start. ``use(live, ...)`` adds, for every excitatory unit and every unit it
does not reach yet, a place where a connection may appear:

  count   +1 when the target fires up to ``reach_ms`` after the source, -1 when the source
          fires up to ``reach_ms`` after the target; x ``idle`` while no input arrives, and
          fading with the rule's own ``tau_ms``. Firing together by chance adds up to nothing.
  birth   at ``need`` the connection appears with the weight of a long-range one, unless its
          target already got ``most`` new ones. From then on it learns, fades and shares the
          target's cap like any other, except that for new ones "just before" means within
          ``reach_ms``: pokes 40 ms apart are further apart than the rule's own 20 ms.

``lot``: at each birth the target gets a connection from a unit drawn by lot instead, so that
as many appear, in the same units, at much the same time. Only firing times enter; nothing here
knows of places or Assemblies. Without ``use`` a life is what fast.c gives (test_grow.py).
"""

from __future__ import annotations

import ctypes as ct
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import split

WIDTH = 16


@dataclass(frozen=True)
class Growth:
    reach_ms: float = 60.0
    need: float = 10.0
    most: int = 8
    weight: float = 0.663  # 0.65 x base weight x gain, a long-range connection's own
    lot: bool = False


CODE = """
/* e's two ends keep firing in this order: let a connection appear at its target */
static void birth(Sim *s, int e) {
    int u = s->dst[e];
    s->spent[e] = 1;
    if (s->births[u] >= s->most) return;
    if (s->lot) {
        int free_ = 0, pick = -1;
        for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) free_ += s->w0[s->in_idx[j]] == 0;
        s->lot = s->lot * 6364136223846793005ULL + 1442695040888963407ULL;
        int k = (int)((s->lot >> 33) % free_);
        for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++)
            if (s->w0[s->in_idx[j]] == 0 && k-- == 0) { pick = s->in_idx[j]; break; }
        e = pick;
    }
    s->births[u]++;
    s->w[e] = s->w0[e] = s->newborn;
}
static void sprout(Sim *s, double t, int u, double much) {
    for (int v = 0; v < s->n; v++) {
        double l = s->last[v];
        if (v == u || !(t - s->reach <= l && l < t)) continue;
        int on = s->pair[v * s->n + u], back = s->pair[u * s->n + v];
        if (back >= 0) s->count[back] -= much;
        if (on < 0) continue;
        s->count[on] += much;
        if (s->count[on] >= s->need && !s->spent[on] && s->w0[on] == 0) birth(s, on);
    }
}
static void *longer(void *p, int was, int now) {
    p = realloc(p, 8 * (size_t)now);
    memset((double *)p + was, 0, 8 * (size_t)(now - was));
    return p;
}
/* the old connections keep their numbers and their order; k silent ones come after them */
void sim_growth(Sim *s, int k, const int *src, const int *dst, const double *delay, double reach,
                double need, int most, double newborn, unsigned long long lot) {
    int m = s->m, all = m + k, n = s->n, was = s->in_ptr[n];
    s->src = realloc(s->src, 4 * all); s->dst = realloc(s->dst, 4 * all);
    s->back = realloc(s->back, 4 * all); memset(s->back + m, -1, 4 * (size_t)k);
    memcpy(s->src + m, src, 4 * k); memcpy(s->dst + m, dst, 4 * k);
    double **part[] = {&s->w, &s->w0, &s->delay, &s->grow, &s->fadex, &s->grown, &s->faded,
                       &s->given, &s->use, &s->cofire};
    for (int i = 0; i < 10; i++) *part[i] = longer(*part[i], m, all);
    memcpy(s->delay + m, delay, 8 * k);
    for (int e = m; e < all; e++) s->grow[e] = s->fadex[e] = 1.0;
    s->pair = malloc(4 * n * n); memset(s->pair, -1, 4 * n * n);
    int *op = calloc(n + 1, 4), *oi = malloc(4 * all), *ip = calloc(n + 1, 4);
    int *ii = malloc(4 * (was + k));
    for (int u = 0, a = 0, b = 0; u < n; u++) {
        for (int j = s->out_ptr[u]; j < s->out_ptr[u + 1]; j++) oi[a++] = s->out_idx[j];
        for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) ii[b++] = s->in_idx[j];
        for (int e = m; e < all; e++) {
            if (s->src[e] == u) oi[a++] = e;
            if (s->dst[e] == u) ii[b++] = e;
        }
        op[u + 1] = a; ip[u + 1] = b;
    }
    free(s->out_ptr); free(s->out_idx); free(s->in_ptr); free(s->in_idx);
    s->out_ptr = op; s->out_idx = oi; s->in_ptr = ip; s->in_idx = ii;
    for (int e = m; e < all; e++) s->pair[s->src[e] * n + s->dst[e]] = e;
    s->count = calloc(all, 8); s->spent = calloc(all, 1); s->births = calloc(n, 4);
    s->old = m; s->m = all; s->reach = reach; s->need = need; s->most = most;
    s->newborn = newborn; s->lot = lot;
}
void sim_start(const Sim *s, double *w0) { memcpy(w0, s->w0, 8 * s->m); }
"""
FIELD = "    int kind;                 /* 0 none"
FIELDS = """    int old;                  /* connections from here on were not there at the start */
    double reach, need, newborn, *count; int most, *pair, *births; char *spent;
    unsigned long long lot;   /* 0: the pair that fires in order gets the connection */
"""
SEND = "            push(s, t + s->delay[e], s->dst[e], s->w[e]);\n"
SILENT = "            if (s->reach > 0 && s->w0[e] == 0) continue;\n"
RUN = "/* counts: n spikes per unit over the run."
IN = "        int e = s->in_idx[j]; double l = s->last[s->src[e]];\n"
NEAR = "        if (!(t - s->window <= l && l < t)) continue;\n"
MUCH = "        double much = busy"
NEW = """        if (s->reach > 0 && s->w0[e] == 0) continue;
        double window = s->reach > 0 && e >= s->old ? s->reach : s->window;
        if (!(t - window <= l && l < t)) continue;
"""
LEARN = "            if (learn && s->kind == 2) learn_use(s, t, u, s->t <= s->busy_until);\n"
SPROUT = """            if (learn && s->reach > 0)
                sprout(s, t, u, s->t <= s->busy_until ? 1.0 : s->idle);
"""
FADE = "                for (int u = 0; u < s->n; u++) s->rate[u] *="
FORGET = """                if (s->reach > 0 && isfinite(s->tau))
                    for (int e = s->old; e < s->m; e++) s->count[e] *= exp(-s->since_fade / s->tau);
"""
END = "    free(s->q); free(s->sp); free(s);\n"
CLEAR = "    free(s->pair); free(s->count); free(s->spent); free(s->births);\n"
EDITS = [
    (END, CLEAR + END),
    (FIELD, FIELDS + FIELD),
    (SEND, SILENT + SEND),
    (IN + NEAR + MUCH, IN + NEW + MUCH),
    (RUN, CODE + RUN),
    (LEARN, LEARN + SPROUT),
    (FADE, FORGET + FADE),
]


def install() -> None:
    """From here on this process runs ``FastLive`` on the library whose fields can grow."""
    split.install(EDITS, "grows")


def missing(live: Any, there: set[tuple[int, int]], senders: set[int]) -> np.ndarray:
    """Every (source, target) from an excitatory unit that is not connected yet."""
    ends = ((s, t) for s in sorted(senders) for t in range(live.n) if s != t)
    return np.array([e for e in ends if e not in there])


def delays(pairs: np.ndarray, width: int = WIDTH) -> np.ndarray:
    """Conduction times as in v04/topology.py: 1 ms and 1.4 ms per unit of distance."""
    (ax, ay), (bx, by) = ((pairs[:, i] % width, pairs[:, i] // width) for i in (0, 1))
    return 1.0 + 1.4 * np.hypot(ax - bx, ay - by)


def use(
    live: Any,
    src: np.ndarray,
    dst: np.ndarray,
    w: np.ndarray,
    g: Growth,
    seed: int,
    width: int = WIDTH,
) -> None:
    """``src``, ``dst``, ``w``: every connection the field has. Call before it runs."""
    if not getattr(live.lib, "grows", False):
        raise RuntimeError("call grow.install() before the field is made")
    there = set(zip(src.tolist(), dst.tolist(), strict=True))
    pairs = missing(live, there, set(src[w > 0].tolist()))
    ints = [pairs[:, i].astype(np.int32) for i in (0, 1)]
    far = delays(pairs, width)
    lot = (2 * seed + 1) * 2654435761 if g.lot else 0
    live.lib.sim_growth(
        live.ptr, len(pairs), *(x.ctypes.data_as(ct.c_void_p) for x in ints),
        far.ctypes.data_as(ct.c_void_p), ct.c_double(g.reach_ms), ct.c_double(g.need), g.most,
        ct.c_double(g.weight), ct.c_ulonglong(lot),
    )  # fmt: skip
    live.new, live.new_delay = pairs, far
    live.pick = np.concatenate([live.pick, np.arange(live.m, live.m + len(pairs))])
    live.m += len(pairs)


def born(live: Any) -> np.ndarray:
    """Rows of (source, target, weight now, delay) of the connections that appeared."""
    w0 = np.zeros(live.m)
    live.lib.sim_start(live.ptr, w0.ctypes.data_as(ct.c_void_p))
    k = len(live.new)
    now = live._get()[0][-k:]
    there = w0[-k:] > 0
    return np.column_stack([live.new, now, live.new_delay])[there]


NEVER = Growth(need=math.inf)
