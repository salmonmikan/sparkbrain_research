/* The continuously running field of use-dependent-forgetting/code/fast.c (copied 2026-12-29 at
 * f756450) where every unit also has properties of its own:
 *   mtau   membrane time constant (18 ms for all at the start), and an optional rule that moves
 *          it with every spike toward kappa x the mean age of the inputs behind that spike
 *   mute   the unit never fires (for lesions and for units not born yet)
 *   young  until this time a connection is firm: cut back and faded as if its resistance were
 *          `firm` times what its use has earned (experiment 10; 0 for all = the rule is off)
 * With the rule off and nothing muted it fires spike for spike like fast.c (test_field.py). */
#include <math.h>
#include <stdlib.h>
#include <string.h>

#define RATE_TAU_MS 10000.0

typedef struct { double t; long c; int target; double cur; } Ev;
typedef struct { double t; int u; } Spike;

typedef struct {
    int n, m;                 /* units, connections */
    double inh, homeo_eta, homeo_target, homeo_period, homeo_min, homeo_max;
    double fat_inc, fat_tau;
    double *pot, *base, *adapt, *refr, *upd, *hcount;
    int *src, *dst;           /* connections in insertion order */
    double *w, *w0, *delay;
    int *out_ptr, *out_idx;   /* outgoing, sorted by (delay, target) */
    int *in_ptr, *in_idx;     /* incoming excitatory, order given by the caller */
    Ev *q; int qn, qcap; long counter;
    double t, since_homeo;
    /* learning */
    int kind;                 /* 0 none, 1 scaled co-firing, 2 use-dependent */
    int gate;                 /* 0 off, 1 on, 2 while an input is given */
    double open_until;
    double eta, window, cap, tau, hold, use_tau, idle, tail, since_fade;
    double busy_until;        /* an input is being given, or was within the last tail ms */
    double *use, *budget, *last;
    double idle_use;          /* what one co-firing counts as use while no input arrives */
    double *grow;             /* growth of each connection while no input arrives, x this */
    double *grown, *faded, *given; /* ledger: weight gained, faded, handed back to the budget */
    double refill, refill_hz; /* a quiet unit's input total returns to its budget, see rule.py */
    double *rate;             /* leaky firing rate of each unit, 1/s */
    double *fadex;            /* fading of each connection, x this (tests only) */
    double *cofire;           /* outside observer's co-firing count (never fades) */
    /* noise: kicks sorted by ms */
    int *nk_ptr, *nk_unit; double *nk_t; int nk_ms; double nk_cur;
    Spike *sp; int spn, spcap;
    /* the units' own properties */
    double *mtau, *an, *aage, *at; int *mute;
    double own_eta, own_kappa, own_lo, own_hi, own_win;
    double *young, firm;
} Sim;

static void *dup(const void *p, size_t b) { void *q = malloc(b ? b : 1); memcpy(q, p, b); return q; }
static int lt(const Ev *a, const Ev *b) { return a->t < b->t || (a->t == b->t && a->c < b->c); }

static void push(Sim *s, double t, int target, double cur) {
    if (s->qn == s->qcap) { s->qcap *= 2; s->q = realloc(s->q, sizeof(Ev) * s->qcap); }
    Ev e = {t, ++s->counter, target, cur};
    int i = s->qn++;
    while (i > 0) { int p = (i - 1) / 2; if (!lt(&e, &s->q[p])) break; s->q[i] = s->q[p]; i = p; }
    s->q[i] = e;
}
static Ev pop(Sim *s) {
    Ev top = s->q[0], e = s->q[--s->qn];
    int i = 0;
    for (;;) {
        int c = 2 * i + 1;
        if (c >= s->qn) break;
        if (c + 1 < s->qn && lt(&s->q[c + 1], &s->q[c])) c++;
        if (!lt(&s->q[c], &e)) break;
        s->q[i] = s->q[c]; i = c;
    }
    s->q[i] = e;
    return top;
}

typedef struct { double hi, lo; } CS;
static void csum(CS *a, double x) { /* Neumaier, as CPython 3.12+ sum() */
    double t = a->hi + x;
    if (fabs(a->hi) >= fabs(x)) a->lo += (a->hi - t) + x; else a->lo += (x - t) + a->hi;
    a->hi = t;
}
static double cget(CS a) { return a.lo != 0.0 && isfinite(a.lo) ? a.hi + a.lo : a.hi; }

Sim *sim_new(int n, int m, const double *phys, const double *base, const int *src, const int *dst,
             const double *w, const double *delay, const int *out_ptr,
             const int *out_idx, const int *in_ptr, const int *in_idx, int nk_ms,
             const int *nk_ptr, const int *nk_unit, const double *nk_t, int kind, int gate,
             const double *rule) {
    Sim *s = calloc(1, sizeof(Sim));
    s->n = n; s->m = m;
    s->inh = phys[0]; s->homeo_eta = phys[1]; s->homeo_target = phys[2]; s->homeo_period = phys[3];
    s->homeo_min = phys[4]; s->homeo_max = phys[5]; s->fat_inc = phys[6]; s->fat_tau = phys[7];
    s->nk_cur = phys[8];
    s->pot = calloc(n, 8); s->adapt = calloc(n, 8); s->refr = calloc(n, 8); s->upd = calloc(n, 8);
    s->hcount = calloc(n, 8); s->base = dup(base, 8 * n);
    s->mtau = malloc(8 * n); for (int u = 0; u < n; u++) s->mtau[u] = 18.0;
    s->an = calloc(n, 8); s->aage = calloc(n, 8); s->at = calloc(n, 8); s->mute = calloc(n, 4);
    s->src = dup(src, 4 * m); s->dst = dup(dst, 4 * m); s->w = dup(w, 8 * m); s->w0 = dup(w, 8 * m);
    s->delay = dup(delay, 8 * m);
    s->out_ptr = dup(out_ptr, 4 * (n + 1)); s->out_idx = dup(out_idx, 4 * m);
    s->in_ptr = dup(in_ptr, 4 * (n + 1)); s->in_idx = dup(in_idx, 4 * in_ptr[n]);
    s->nk_ms = nk_ms; s->nk_ptr = dup(nk_ptr, 4 * (nk_ms + 1));
    s->nk_unit = dup(nk_unit, 4 * nk_ptr[nk_ms]); s->nk_t = dup(nk_t, 8 * nk_ptr[nk_ms]);
    s->qcap = 1 << 14; s->q = malloc(sizeof(Ev) * s->qcap);
    s->spcap = 1 << 12; s->sp = malloc(sizeof(Spike) * s->spcap);
    s->kind = kind; s->gate = gate; s->open_until = -1.0;
    s->eta = rule[0]; s->window = rule[1]; s->cap = rule[2]; s->tau = rule[3]; s->hold = rule[4];
    s->use_tau = rule[5]; s->idle = rule[6]; s->tail = rule[7]; s->idle_use = rule[8]; s->busy_until = -1.0;
    s->refill = rule[9]; s->refill_hz = rule[10];
    s->rate = calloc(n, 8); s->fadex = malloc(8 * m); for (int e = 0; e < m; e++) s->fadex[e] = 1.0;
    s->grow = malloc(8 * m); for (int e = 0; e < m; e++) s->grow[e] = 1.0;
    s->grown = calloc(m, 8); s->faded = calloc(m, 8); s->given = calloc(m, 8);
    s->use = calloc(m, 8); s->young = calloc(m, 8); s->firm = 1.0; s->cofire = calloc(m, 8); s->budget = calloc(n, 8); s->last = malloc(8 * n);
    for (int u = 0; u < n; u++) {
        s->last[u] = -INFINITY;
        if (kind == 1) { CS a = {0, 0}; for (int j = in_ptr[u]; j < in_ptr[u + 1]; j++) csum(&a, w[in_idx[j]]); s->budget[u] = cget(a); }
        else { double a = 0; for (int j = in_ptr[u]; j < in_ptr[u + 1]; j++) a += w[in_idx[j]]; s->budget[u] = a; }
    }
    return s;
}

Sim *sim_clone(const Sim *o) {
    Sim *s = dup(o, sizeof(Sim));
    int n = o->n, m = o->m;
#define D(f, b) s->f = dup(o->f, b)
    D(pot, 8*n); D(base, 8*n); D(adapt, 8*n); D(refr, 8*n); D(upd, 8*n); D(hcount, 8*n);
    D(mtau, 8*n); D(an, 8*n); D(aage, 8*n); D(at, 8*n); D(mute, 4*n);
    D(src, 4*m); D(dst, 4*m); D(w, 8*m); D(w0, 8*m); D(delay, 8*m);
    D(out_ptr, 4*(n+1)); D(out_idx, 4*m); D(in_ptr, 4*(n+1)); D(in_idx, 4*o->in_ptr[n]);
    D(grow, 8*m); D(fadex, 8*m); D(rate, 8*n); D(grown, 8*m); D(faded, 8*m); D(given, 8*m); D(use, 8*m); D(young, 8*m); D(cofire, 8*m); D(budget, 8*n); D(last, 8*n);
    D(nk_ptr, 4*(o->nk_ms+1)); D(nk_unit, 4*o->nk_ptr[o->nk_ms]); D(nk_t, 8*o->nk_ptr[o->nk_ms]);
#undef D
    s->q = malloc(sizeof(Ev) * o->qcap); memcpy(s->q, o->q, sizeof(Ev) * o->qn);
    s->sp = malloc(sizeof(Spike) * o->spcap);
    return s;
}
void sim_free(Sim *s) {
    free(s->mtau); free(s->an); free(s->aage); free(s->at); free(s->mute);
    free(s->pot); free(s->base); free(s->adapt); free(s->refr); free(s->upd); free(s->hcount);
    free(s->src); free(s->dst); free(s->w); free(s->w0); free(s->delay);
    free(s->out_ptr); free(s->out_idx); free(s->in_ptr); free(s->in_idx); free(s->use);
    free(s->grow); free(s->fadex); free(s->rate); free(s->grown); free(s->faded); free(s->given);
    free(s->young); free(s->cofire); free(s->budget); free(s->last); free(s->nk_ptr); free(s->nk_unit); free(s->nk_t);
    free(s->q); free(s->sp); free(s);
}
void sim_own(Sim *s, double eta, double kappa, double lo, double hi, double win) {
    s->own_eta = eta; s->own_kappa = kappa; s->own_lo = lo; s->own_hi = hi; s->own_win = win;
}
void sim_set(Sim *s, const double *w, const double *base, const double *mtau) {
    memcpy(s->w, w, 8 * s->m); memcpy(s->base, base, 8 * s->n); memcpy(s->mtau, mtau, 8 * s->n);
}
void sim_state(const Sim *s, double *w, double *base, double *mtau) {
    memcpy(w, s->w, 8 * s->m); memcpy(base, s->base, 8 * s->n); memcpy(mtau, s->mtau, 8 * s->n);
}
void sim_use(const Sim *s, double *use) { memcpy(use, s->use, 8 * s->m); }
void sim_set_use(Sim *s, const double *use) { memcpy(s->use, use, 8 * s->m); }
void sim_young(Sim *s, const double *until, double firm) { memcpy(s->young, until, 8 * s->m); s->firm = firm; }
void sim_mute(Sim *s, const int *mute) { memcpy(s->mute, mute, 4 * s->n); }
void sim_homeo(Sim *s, double eta) { s->homeo_eta = eta; }
void sim_gate(Sim *s, int gate) { s->gate = gate; }
void sim_grow(Sim *s, const double *grow) { memcpy(s->grow, grow, 8 * s->m); }
void sim_fadex(Sim *s, const double *x) { memcpy(s->fadex, x, 8 * s->m); }
void sim_ledger(const Sim *s, double *grown, double *faded, double *given) {
    memcpy(grown, s->grown, 8 * s->m); memcpy(faded, s->faded, 8 * s->m); memcpy(given, s->given, 8 * s->m);
}
void sim_tau(Sim *s, double tau) { s->tau = tau; }
/* the settings the runtime can switch while running */
void sim_switch(Sim *s, double tau, double idle, double idle_use, double refill, double refill_hz) {
    s->tau = tau; s->idle = idle; s->idle_use = idle_use; s->refill = refill; s->refill_hz = refill_hz;
}
void sim_inject(Sim *s, int k, const double *off, const int *unit, const double *cur) {
    double span = 0;
    for (int i = 0; i < k; i++) { push(s, s->t + off[i], unit[i], cur[i]); if (off[i] > span) span = off[i]; }
    double until = s->t + span + 1.0;
    if (until > s->open_until) s->open_until = until;
    if (until + s->tail > s->busy_until) s->busy_until = until + s->tail;
}
void sim_get(const Sim *s, double *w, double *use, double *cofire, double *base) {
    memcpy(w, s->w, 8 * s->m); memcpy(use, s->use, 8 * s->m); memcpy(cofire, s->cofire, 8 * s->m);
    memcpy(base, s->base, 8 * s->n);
}

static int by_target(const void *a, const void *b) {
    const Ev *x = a, *y = b;
    if (x->target != y->target) return x->target < y->target ? -1 : 1;
    return x->c < y->c ? -1 : x->c > y->c;
}
static int by_time(const void *a, const void *b) {
    const Spike *x = a, *y = b;
    if (x->t != y->t) return x->t < y->t ? -1 : 1;
    return x->u - y->u;
}

/* number and mean age of the excitatory inputs since the unit's last spike, fading with own_win */
static void age_inputs(Sim *s, double t, int u, const Ev *g, int k) {
    double el = t - s->at[u], f = exp(-el / s->own_win);
    s->aage[u] = (s->aage[u] + s->an[u] * el) * f; s->an[u] *= f; s->at[u] = t;
    for (int i = 0; i < k; i++) if (g[i].cur > 0) s->an[u] += 1.0;
}
static void own_step(Sim *s, int u) {
    if (s->an[u] > 0) {
        double x = s->mtau[u] + s->own_eta * (s->own_kappa * s->aage[u] / s->an[u] - s->mtau[u]);
        s->mtau[u] = x < s->own_lo ? s->own_lo : x > s->own_hi ? s->own_hi : x;
    }
    s->an[u] = s->aage[u] = 0;
}

static void deliver(Sim *s, double t, Ev *g, int k) {
    qsort(g, k, sizeof(Ev), by_target);
    for (int a = 0; a < k;) {
        int u = g[a].target, b = a, a0 = a;
        CS p = {0, 0}, q = {0, 0};
        for (; b < k && g[b].target == u; b++) {
            csum(&p, g[b].cur > 0 ? g[b].cur : 0.0); csum(&q, -g[b].cur > 0 ? -g[b].cur : 0.0);
        }
        int k0 = b - a0; a = b;
        double el = t - s->upd[u];
        if (el > 0) { s->pot[u] *= exp(-el / s->mtau[u]); s->adapt[u] *= exp(-el / s->fat_tau); s->upd[u] = t; }
        double net = cget(p) - cget(q);
        if (t < s->refr[u]) { s->pot[u] += net < 0 ? net : 0.0; continue; }
        s->pot[u] += net;
        if (s->own_eta > 0) age_inputs(s, t, u, g + a0, k0);
        double thr = s->base[u] + (s->adapt[u] > 0 ? s->adapt[u] : 0.0);
        if (s->pot[u] + 1e-12 < thr || s->mute[u]) continue;
        if (s->own_eta > 0) own_step(s, u);
        s->pot[u] = 0; s->adapt[u] += s->fat_inc; s->refr[u] = t + 3.0;
        if (s->spn == s->spcap) { s->spcap *= 2; s->sp = realloc(s->sp, sizeof(Spike) * s->spcap); }
        s->sp[s->spn].t = t; s->sp[s->spn++].u = u;
        for (int j = s->out_ptr[u]; j < s->out_ptr[u + 1]; j++) {
            int e = s->out_idx[j];
            push(s, t + s->delay[e], s->dst[e], s->w[e]);
        }
    }
}

static void learn_cofire(Sim *s, double t, int u) {
    int changed = 0, a = s->in_ptr[u], b = s->in_ptr[u + 1];
    for (int j = a; j < b; j++) {
        int e = s->in_idx[j]; double l = s->last[s->src[e]];
        if (!(t - s->window <= l && l < t)) continue;
        double x = s->w[e] + s->eta * s->w0[e], c = s->cap * s->w0[e];
        s->w[e] = x < c ? x : c; changed = 1;
    }
    if (!changed) return;
    CS tot = {0, 0};
    for (int j = a; j < b; j++) csum(&tot, s->w[s->in_idx[j]]);
    double f = s->budget[u] / cget(tot);
    for (int j = a; j < b; j++) s->w[s->in_idx[j]] *= f;
}
/* how much a connection resists being cut back and fading */
static double resist(const Sim *s, int e) {
    double r = 1.0 + s->hold * s->use[e];
    return s->t < s->young[e] ? r * s->firm : r;
}
static void learn_use(Sim *s, double t, int u, int busy) {
    double used = busy ? 1.0 : s->idle_use;
    int changed = 0, a = s->in_ptr[u], b = s->in_ptr[u + 1];
    for (int j = a; j < b; j++) {
        int e = s->in_idx[j]; double l = s->last[s->src[e]];
        if (!(t - s->window <= l && l < t)) continue;
        double much = busy ? 1.0 : s->idle * s->grow[e], was = s->w[e];
        double x = s->w[e] + much * s->eta * s->w0[e], c = s->cap * s->w0[e];
        if (s->w[e] > c) c = s->w[e];
        s->w[e] = x < c ? x : c; s->use[e] += used; changed = 1;
        s->grown[e] += s->w[e] - was;
    }
    if (!changed) return;
    double tot = 0;
    for (int j = a; j < b; j++) tot += s->w[s->in_idx[j]];
    double over = tot - s->budget[u];
    for (int pass = 0; pass < b - a && over > 1e-12; pass++) {
        double share = 0, left = over;
        for (int j = a; j < b; j++) { int e = s->in_idx[j]; share += s->w[e] / resist(s, e); }
        if (share <= 0) return;
        for (int j = a; j < b; j++) {
            int e = s->in_idx[j];
            double part = s->w[e] / resist(s, e), give = over * part / share;
            if (s->w[e] < give) give = s->w[e];
            s->w[e] -= give; left -= give; s->given[e] += give;
        }
        over = left;
    }
}

/* a unit that fires less than refill_hz: its inputs grow in proportion, toward its budget */
static void refill(Sim *s) {
    double part = 1.0 - exp(-s->since_fade / s->refill);
    for (int u = 0; u < s->n; u++) {
        double quiet = 1.0 - s->rate[u] / s->refill_hz, total = 0.0;
        if (quiet <= 0.0) continue;
        for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) total += s->w[s->in_idx[j]];
        if (total <= 0.0 || total >= s->budget[u]) continue;
        double by = 1.0 + (s->budget[u] - total) * part * quiet / total;
        for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) {
            int e = s->in_idx[j];
            double was = s->w[e], x = was * by, c = s->cap * s->w0[e];
            if (was > c) c = was;
            s->w[e] = x < c ? x : c;
            s->grown[e] += s->w[e] - was;
        }
    }
}

/* counts: n spikes per unit over the run. trace (may be NULL): spikes per ms. */
void sim_run(Sim *s, int ms, double *counts, int *trace) {
    static __thread Ev *g = 0; static __thread int gcap = 0;
    for (int step = 0; step < ms; step++) {
        int k0 = (int)s->t;
        for (int j = s->nk_ptr[k0]; j < s->nk_ptr[k0 + 1]; j++) push(s, s->nk_t[j], s->nk_unit[j], s->nk_cur);
        double end = s->t + 1.0;
        s->spn = 0;
        while (s->qn && s->q[0].t <= end) {
            double t = s->q[0].t; int k = 0;
            while (s->qn && s->q[0].t == t) {
                if (k == gcap) { gcap = gcap ? 2 * gcap : 1024; g = realloc(g, sizeof(Ev) * gcap); }
                g[k++] = pop(s);
            }
            deliver(s, t, g, k);
        }
        if (s->inh > 0 && s->spn) {
            double c = -s->inh * s->spn / s->n;
            for (int u = 0; u < s->n; u++) push(s, end + 1.0, u, c);
        }
        s->t = end;
        for (int i = 0; i < s->spn; i++) { s->hcount[s->sp[i].u]++; counts[s->sp[i].u]++; }
        if (trace) trace[step] = s->spn;
        s->since_homeo += 1.0;
        if (s->homeo_eta > 0 && s->since_homeo >= s->homeo_period) {
            for (int u = 0; u < s->n; u++) {
                double r = s->hcount[u] / (s->since_homeo / 1000.0);
                double x = s->base[u] + s->homeo_eta * (r - s->homeo_target);
                s->base[u] = x < s->homeo_min ? s->homeo_min : x > s->homeo_max ? s->homeo_max : x;
                s->hcount[u] = 0;
            }
            s->since_homeo = 0;
        }
        int learn = s->gate == 1 || (s->gate == 2 && s->t <= s->open_until);
        qsort(s->sp, s->spn, sizeof(Spike), by_time);
        for (int i = 0; i < s->spn; i++) {
            double t = s->sp[i].t; int u = s->sp[i].u;
            for (int j = s->in_ptr[u]; j < s->in_ptr[u + 1]; j++) {
                int e = s->in_idx[j]; double l = s->last[s->src[e]];
                if (t - 20.0 <= l && l < t) s->cofire[e] += 1.0;
            }
            if (learn && s->kind == 1) learn_cofire(s, t, u);
            if (learn && s->kind == 2) learn_use(s, t, u, s->t <= s->busy_until);
            if (learn && s->kind == 2) s->rate[u] += 1000.0 / RATE_TAU_MS;
            s->last[u] = t;
        }
        if (s->kind == 2 && s->gate == 1) {
            s->since_fade += 1.0;
            if (s->since_fade >= 50.0) {
                for (int j = 0; j < s->in_ptr[s->n]; j++) {
                    int e = s->in_idx[j]; double was = s->w[e];
                    if (isfinite(s->tau)) s->w[e] *= exp(-s->since_fade * s->fadex[e] / (s->tau * resist(s, e)));
                    s->faded[e] += was - s->w[e];
                    if (isfinite(s->use_tau)) s->use[e] *= exp(-s->since_fade / s->use_tau);
                }
                if (isfinite(s->refill)) refill(s);
                for (int u = 0; u < s->n; u++) s->rate[u] *= exp(-s->since_fade / RATE_TAU_MS);
                s->since_fade = 0;
            }
        }
    }
}

/* --- the lab: roles of units, on a settled and frozen field (gate 0, homeo_eta 0) ---------- */

/* put the scratch copy c back to where o is; weights and properties never change in a lab */
static void rewind_to(Sim *c, const Sim *o) {
    int n = o->n;
    memcpy(c->pot, o->pot, 8 * n); memcpy(c->adapt, o->adapt, 8 * n);
    memcpy(c->refr, o->refr, 8 * n); memcpy(c->upd, o->upd, 8 * n);
    memcpy(c->last, o->last, 8 * n); memcpy(c->mute, o->mute, 4 * n);
    if (c->qcap < o->qn) { c->qcap = o->qcap; c->q = realloc(c->q, sizeof(Ev) * c->qcap); }
    memcpy(c->q, o->q, sizeof(Ev) * o->qn);
    c->qn = o->qn; c->counter = o->counter; c->t = o->t; c->spn = 0; c->since_homeo = 0;
}
static void poke_units(Sim *c, int k, const int *unit, double cur) {
    for (int i = 0; i < k; i++) push(c, c->t, unit[i], cur);
}
/* out: k x 4, added to: spikes of all others in the next ms after one extra spike of the unit,
 * and with the unit silent after each of two pokes and after none (see lab.py) */
void lab_units(const Sim *s, int k, const int *unit, int ka, const int *a, int kb, const int *b,
               double cur, double kick, int ms, double *out) {
    Sim *c = sim_clone(s);
    double *n = malloc(8 * s->n);
    for (int i = 0; i < k; i++) {
        int u = unit[i];
        for (int what = 0; what < 4; what++) {
            rewind_to(c, s);
            memset(n, 0, 8 * s->n);
            if (what == 0) push(c, c->t, u, kick); else c->mute[u] = 1;
            if (what == 1) poke_units(c, ka, a, cur);
            if (what == 2) poke_units(c, kb, b, cur);
            sim_run(c, ms, n, 0);
            double sum = 0;
            for (int v = 0; v < s->n; v++) if (v != u) sum += n[v];
            out[4 * i + what] += sum;
        }
    }
    free(n); sim_free(c);
}
