/* The runtime's field (sparkbrain.runtime.LiveField) with the use-dependent rule, in C, plus
 * one thing: units can be born and can die while it runs. With no birth it is spike-for-spike
 * the runtime (test_grow.py). Taken from research/use-dependent-forgetting/code/fast.c. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { INNER, TAP, KICK, INHIBIT };
typedef struct { double t; long c; int target, kind; double cur; } Ev;
typedef struct { double t, own; int u; } Spike;
typedef struct { int n, cap; int *e; } List;

typedef struct {
    int n0, n, cap_n;               /* units of the field, slots in use, room */
    int m0, m, cap_m;               /* the same for connections */
    double inh, h_eta, h_target, h_period, h_min, h_max, fat_inc, fat_tau;
    double *pot, *drv, *base, *adapt, *refr, *upd, *hcount, *last, *budget;
    double *fade;                   /* how long a push lasts in a unit, ms (18 in the field) */
    char *alive, *homeo, *apart;    /* apart: its links stand outside the shared budget */
    double slower;                  /* links out of ``apart`` units fade this many times slower */
    int by_hit;                     /* links of ``apart`` units: kept by sim_hit, not by firing together */
    int *src, *dst; char *born;
    double *w, *w0, *delay, *use;
    List *out, *in;                 /* in: excitatory only */
    Ev *q; int qn, qcap; long counter;
    double t, since_homeo, since_fade;
    int learn;
    double eta, window, cap, tau, hold, idle, tail, busy_until;
    const int *nk_ptr, *nk_unit; const double *nk_t; double nk_cur; int nk_from;
    Spike *sp; int spn, spcap;
} Sim;

static void *dup(const void *p, size_t used, size_t room) {
    void *q = calloc(room ? room : 1, 1); memcpy(q, p, used); return q;
}
static int lt(const Ev *a, const Ev *b) { return a->t < b->t || (a->t == b->t && a->c < b->c); }
static void push(Sim *s, double t, int target, double cur, int kind) {
    if (s->qn == s->qcap) { s->qcap *= 2; s->q = realloc(s->q, sizeof(Ev) * s->qcap); }
    Ev e = {t, ++s->counter, target, kind, cur};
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
static void add(List *l, int e) {
    if (l->n == l->cap) { l->cap = l->cap ? 2 * l->cap : 8; l->e = realloc(l->e, sizeof(int) * l->cap); }
    l->e[l->n++] = e;
}
static void drop(List *l, int e) {
    int k = 0;
    for (int j = 0; j < l->n; j++) if (l->e[j] != e) l->e[k++] = l->e[j];
    l->n = k;
}

/* Neumaier, as CPython 3.12+ sum() */
typedef struct { double hi, lo; } CS;
static void csum(CS *a, double x) {
    double t = a->hi + x;
    if (fabs(a->hi) >= fabs(x)) a->lo += (a->hi - t) + x; else a->lo += (x - t) + a->hi;
    a->hi = t;
}
static double cget(CS a) { return a.lo != 0.0 && isfinite(a.lo) ? a.hi + a.lo : a.hi; }

Sim *sim_new(int n, int m, int cap_n, int cap_m, const double *phys, const double *base,
             const int *src, const int *dst, const double *w, const double *delay,
             const int *out_ptr, const int *out_idx, const int *in_ptr, const int *in_idx,
             const int *nk_ptr, const int *nk_unit, const double *nk_t, int learn,
             const double *rule) {
    Sim *s = calloc(1, sizeof(Sim));
    s->n0 = s->n = n; s->m0 = s->m = m; s->cap_n = cap_n; s->cap_m = cap_m;
    s->inh = phys[0]; s->h_eta = phys[1]; s->h_target = phys[2]; s->h_period = phys[3];
    s->h_min = phys[4]; s->h_max = phys[5]; s->fat_inc = phys[6]; s->fat_tau = phys[7];
    s->nk_cur = phys[8];
    s->pot = calloc(cap_n, 8); s->drv = calloc(cap_n, 8); s->adapt = calloc(cap_n, 8);
    s->refr = calloc(cap_n, 8); s->upd = calloc(cap_n, 8); s->hcount = calloc(cap_n, 8);
    s->budget = calloc(cap_n, 8); s->last = calloc(cap_n, 8); s->fade = calloc(cap_n, 8);
    s->base = dup(base, 8 * n, 8 * cap_n);
    s->alive = calloc(cap_n, 1); s->apart = calloc(cap_n, 1); s->homeo = calloc(cap_n, 1);
    s->src = dup(src, 4 * m, 4 * cap_m); s->dst = dup(dst, 4 * m, 4 * cap_m);
    s->born = calloc(cap_m, 1);
    s->w = dup(w, 8 * m, 8 * cap_m); s->w0 = dup(w, 8 * m, 8 * cap_m);
    s->delay = dup(delay, 8 * m, 8 * cap_m); s->use = calloc(cap_m, 8);
    s->out = calloc(cap_n, sizeof(List)); s->in = calloc(cap_n, sizeof(List));
    for (int u = 0; u < cap_n; u++) { s->last[u] = -INFINITY; s->fade[u] = 18.0; }
    for (int u = 0; u < n; u++) {
        s->alive[u] = s->homeo[u] = 1;
        for (int j = out_ptr[u]; j < out_ptr[u + 1]; j++) add(&s->out[u], out_idx[j]);
        for (int j = in_ptr[u]; j < in_ptr[u + 1]; j++) { add(&s->in[u], in_idx[j]); s->budget[u] += w[in_idx[j]]; }
    }
    s->nk_ptr = nk_ptr; s->nk_unit = nk_unit; s->nk_t = nk_t; /* owned by the caller */
    s->qcap = 1 << 14; s->q = malloc(sizeof(Ev) * s->qcap);
    s->spcap = 1 << 12; s->sp = malloc(sizeof(Spike) * s->spcap);
    s->learn = learn; s->busy_until = -1.0; s->slower = 1.0;
    s->eta = rule[0]; s->window = rule[1]; s->cap = rule[2]; s->tau = rule[3];
    s->hold = rule[4]; s->idle = rule[5]; s->tail = rule[6];
    return s;
}

Sim *sim_clone(const Sim *o) {
    Sim *s = dup(o, sizeof(Sim), sizeof(Sim));
    size_t n = o->cap_n, m = o->cap_m;
#define D(f, b) s->f = dup(o->f, b, b)
    D(pot, 8*n); D(drv, 8*n); D(base, 8*n); D(adapt, 8*n); D(refr, 8*n); D(upd, 8*n);
    D(hcount, 8*n); D(last, 8*n); D(budget, 8*n); D(fade, 8*n); D(alive, n); D(homeo, n); D(apart, n);
    D(src, 4*m); D(dst, 4*m); D(born, m); D(w, 8*m); D(w0, 8*m); D(delay, 8*m); D(use, 8*m);
    D(out, sizeof(List)*n); D(in, sizeof(List)*n);
#undef D
    for (size_t u = 0; u < n; u++) {
        s->out[u].e = dup(o->out[u].e ? (void *)o->out[u].e : (void *)"", 4 * o->out[u].n, 4 * o->out[u].cap);
        s->in[u].e = dup(o->in[u].e ? (void *)o->in[u].e : (void *)"", 4 * o->in[u].n, 4 * o->in[u].cap);
    }
    s->q = dup(o->q, sizeof(Ev) * o->qn, sizeof(Ev) * o->qcap);
    s->sp = malloc(sizeof(Spike) * o->spcap);
    return s;
}
void sim_free(Sim *s) {
    for (int u = 0; u < s->cap_n; u++) { free(s->out[u].e); free(s->in[u].e); }
    void *all[] = {s->pot, s->drv, s->base, s->adapt, s->refr, s->upd, s->hcount, s->last,
                   s->budget, s->fade, s->alive, s->homeo, s->apart, s->src, s->dst, s->born, s->w, s->w0, s->delay,
                   s->use, s->out, s->in, s->q, s->sp, s};
    for (size_t i = 0; i < sizeof all / sizeof *all; i++) free(all[i]);
}
void sim_learn(Sim *s, int on) { s->learn = on; }
/* Other noise from now on; ptr[0] is the ms that comes next. */
void sim_noise(Sim *s, const int *ptr, const int *unit, const double *t) {
    s->nk_from = (int)s->t; s->nk_ptr = ptr; s->nk_unit = unit; s->nk_t = t;
}
void sim_inject(Sim *s, int k, const double *off, const int *unit, const double *cur) {
    double span = 0;
    for (int i = 0; i < k; i++) { push(s, s->t + off[i], unit[i], cur[i], TAP); if (off[i] > span) span = off[i]; }
    double until = s->t + span + 1.0 + s->tail;
    if (until > s->busy_until) s->busy_until = until;
}
void sim_get(const Sim *s, double *w, double *use, double *base, int *src, int *dst, char *alive) {
    memcpy(w, s->w, 8 * s->cap_m); memcpy(use, s->use, 8 * s->cap_m); memcpy(base, s->base, 8 * s->cap_n);
    memcpy(src, s->src, 4 * s->cap_m); memcpy(dst, s->dst, 4 * s->cap_m); memcpy(alive, s->alive, s->cap_n);
}

/* The inside push on each unit now (the same as ``own`` below, before dividing). */
void sim_push(const Sim *s, double *out) {
    for (int u = 0; u < s->n; u++) out[u] = s->alive[u] ? s->drv[u] * exp(-(s->t - s->upd[u]) / s->fade[u]) : 0;
}

/* A new unit u with its connections. Slots of the dead are used again. ``apart``:
 * its links stand next to what their targets had (never above the weight they were born
 * with, never trimmed). Otherwise they share the target's fixed incoming total. */
int sim_birth(Sim *s, double threshold, double fade, int homeo, int apart, int ki, const int *from,
              const double *win, const double *din, int ko, const int *to, const double *wout,
              const double *dout) {
    int u = s->n0;
    while (u < s->n && s->alive[u]) u++;
    if (u == s->cap_n) return -1;
    if (u == s->n) s->n++;
    s->pot[u] = s->drv[u] = s->adapt[u] = s->hcount[u] = s->budget[u] = 0;
    s->refr[u] = 0; s->upd[u] = s->t; s->last[u] = -INFINITY;
    s->base[u] = threshold; s->fade[u] = fade; s->alive[u] = 1; s->homeo[u] = homeo; s->apart[u] = apart;
    int e = 0;
    e = s->m0;
    for (int i = 0; i < ki + ko; i++) {
        while (e < s->m && s->src[e] >= 0) e++;
        if (e == s->cap_m) return -2;
        if (e == s->m) s->m++;
        int in = i < ki, j = in ? i : i - ki;
        s->src[e] = in ? from[j] : u; s->dst[e] = in ? u : to[j];
        s->w[e] = s->w0[e] = in ? win[j] : wout[j];
        s->delay[e] = in ? din[j] : dout[j];
        s->use[e] = 0; s->born[e] = 1;
        add(&s->out[s->src[e]], e); add(&s->in[s->dst[e]], e);
        if (in) s->budget[u] += s->w[e];
    }
    return u;
}
static int by_heap(const void *a, const void *b) { return lt(a, b) ? -1 : lt(b, a); }
void sim_death(Sim *s, int u) {
    for (int e = s->m0; e < s->m; e++) {
        if (s->src[e] < 0 || (s->src[e] != u && s->dst[e] != u)) continue;
        drop(&s->out[s->src[e]], e); drop(&s->in[s->dst[e]], e);
        s->src[e] = -1; s->w[e] = 0;
    }
    s->alive[u] = 0;
    /* what was on its way to u is lost: the slot can belong to another unit by then */
    int k = 0;
    for (int i = 0; i < s->qn; i++) if (s->q[i].target != u) s->q[k++] = s->q[i];
    s->qn = k;
    qsort(s->q, k, sizeof(Ev), by_heap); /* sorted is a heap */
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

static void deliver(Sim *s, double t, Ev *g, int k) {
    qsort(g, k, sizeof(Ev), by_target);
    for (int a = 0; a < k;) {
        int u = g[a].target, b = a;
        CS p = {0, 0}, q = {0, 0};
        double inner = 0;
        for (; b < k && g[b].target == u; b++) {
            csum(&p, g[b].cur > 0 ? g[b].cur : 0.0); csum(&q, -g[b].cur > 0 ? -g[b].cur : 0.0);
            if (g[b].kind == INNER || g[b].kind == INHIBIT) inner += g[b].cur;
        }
        a = b;
        if (!s->alive[u]) continue;
        double el = t - s->upd[u];
        if (el > 0) {
            double f = exp(-el / s->fade[u]);
            s->pot[u] *= f; s->drv[u] *= f; s->adapt[u] *= exp(-el / s->fat_tau); s->upd[u] = t;
        }
        double net = cget(p) - cget(q), before = s->drv[u];
        s->drv[u] += inner;
        if (t < s->refr[u]) { s->pot[u] += net < 0 ? net : 0.0; continue; }
        s->pot[u] += net;
        double thr = s->base[u] + (s->adapt[u] > 0 ? s->adapt[u] : 0.0);
        if (s->pot[u] + 1e-12 < thr) continue;
        if (s->spn == s->spcap) { s->spcap *= 2; s->sp = realloc(s->sp, sizeof(Spike) * s->spcap); }
        Spike x = {t, (before > s->drv[u] ? before : s->drv[u]) / thr, u};
        s->sp[s->spn++] = x;
        s->pot[u] = 0; s->adapt[u] += s->fat_inc; s->refr[u] = t + 3.0;
        for (int j = 0; j < s->out[u].n; j++) {
            int e = s->out[u].e[j];
            push(s, t + s->delay[e], s->dst[e], s->w[e], INNER);
        }
    }
}

static int outside(const Sim *s, int e) { return s->born[e] && (s->apart[s->src[e]] || s->apart[s->dst[e]]); }
/* What unit u announced came: its links to these targets are back at full strength and used
 * once more. */
void sim_hit(Sim *s, int u, int k, const int *target) {
    for (int j = 0; j < s->out[u].n; j++) {
        int e = s->out[u].e[j];
        for (int i = 0; i < k; i++) if (s->dst[e] == target[i]) { s->w[e] = s->w0[e]; s->use[e] += 1; }
    }
}
/* The same, but each link becomes harder to forget by 1 + ``flat`` + ``much`` times the share
 * it had faded by since it was last right. */
void sim_hit_faded(Sim *s, int u, int k, const int *target, double much, double flat) {
    for (int j = 0; j < s->out[u].n; j++) {
        int e = s->out[u].e[j];
        for (int i = 0; i < k; i++) if (s->dst[e] == target[i]) {
            double faded = 1.0 - s->w[e] / s->w0[e];
            s->w[e] = s->w0[e]; s->use[e] += 1.0 + flat + much * (faded > 0 ? faded : 0);
        }
    }
}
/* The links out of unit u count as used this often. */
void sim_used(Sim *s, int u, double use) {
    for (int j = 0; j < s->out[u].n; j++) s->use[s->out[u].e[j]] = use;
}
/* Unit u from now on fires on other terms: its threshold, how long a push lasts in it, and
 * its links in times ``much``. */
void sim_retune(Sim *s, int u, double threshold, double fade, double much) {
    s->base[u] = threshold; s->fade[u] = fade;
    for (int j = 0; j < s->in[u].n; j++) { s->w[s->in[u].e[j]] *= much; s->w0[s->in[u].e[j]] *= much; }
}
/* Unit u keeps its life, its links out and how often they were right, and listens to other
 * units from now on. ``lag``: how late what it says arrives. */
int sim_rewire(Sim *s, int u, int ki, const int *from, const double *win, const double *din, double lag) {
    while (s->in[u].n) {
        int e = s->in[u].e[0];
        drop(&s->out[s->src[e]], e); drop(&s->in[u], e);
        s->src[e] = -1; s->w[e] = 0;
    }
    s->budget[u] = 0;
    int e = s->m0;
    for (int i = 0; i < ki; i++) {
        while (e < s->m && s->src[e] >= 0) e++;
        if (e == s->cap_m) return -1;
        if (e == s->m) s->m++;
        s->src[e] = from[i]; s->dst[e] = u; s->w[e] = s->w0[e] = win[i]; s->delay[e] = din[i];
        s->use[e] = 0; s->born[e] = 1;
        add(&s->out[from[i]], e); add(&s->in[u], e); s->budget[u] += win[i];
    }
    for (int j = 0; j < s->out[u].n; j++) s->delay[s->out[u].e[j]] = lag;
    return 0;
}
void sim_slower(Sim *s, double times) { s->slower = times; }
void sim_by_hit(Sim *s, int on) { s->by_hit = on; }
static void learn_use(Sim *s, double t, int u, double much) {
    int changed = 0; List *l = &s->in[u];
    for (int j = 0; j < l->n; j++) {
        int e = l->e[j]; double at = s->last[s->src[e]];
        if (s->by_hit && outside(s, e)) continue;
        if (s->born[e]) at += s->delay[e] - 1e-6; /* long delays: count from arrival */
        if (!(t - s->window <= at && at < t)) continue;
        double x = s->w[e] + much * s->eta * s->w0[e], c = outside(s, e) ? s->w0[e] : s->cap * s->w0[e];
        if (s->w[e] > c) c = s->w[e];
        s->w[e] = x < c ? x : c; s->use[e] += much; changed = 1;
    }
    if (!changed) return;
    double tot = 0;
    for (int j = 0; j < l->n; j++) if (!outside(s, l->e[j])) tot += s->w[l->e[j]];
    double over = tot - s->budget[u];
    for (int pass = 0; pass < l->n && over > 1e-12; pass++) {
        double share = 0, left = over;
        for (int j = 0; j < l->n; j++) { int e = l->e[j]; if (!outside(s, e)) share += s->w[e] / (1.0 + s->hold * s->use[e]); }
        if (share <= 0) return;
        for (int j = 0; j < l->n; j++) {
            int e = l->e[j];
            if (outside(s, e)) continue;
            double part = s->w[e] / (1.0 + s->hold * s->use[e]), give = over * part / share;
            if (s->w[e] < give) give = s->w[e];
            s->w[e] -= give; left -= give;
        }
        over = left;
    }
}

/* One ms. Spikes go to t, u and own: how far the field itself was pushing the unit to fire
 * (everything that reached it from inside, excitation less inhibition, fading like the
 * potential but not used up by a spike) as a share of its threshold. */
int sim_step(Sim *s, int room, double *st, int *su, double *own) {
    static __thread Ev *g = 0; static __thread int gcap = 0;
    int k0 = (int)s->t - s->nk_from;
    for (int j = s->nk_ptr[k0]; j < s->nk_ptr[k0 + 1]; j++)
        if (s->nk_unit[j] < s->n0 || (s->nk_unit[j] < s->n && s->alive[s->nk_unit[j]] && s->homeo[s->nk_unit[j]]))
            push(s, s->nk_from + s->nk_t[j], s->nk_unit[j], s->nk_cur, KICK);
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
        double c = -s->inh * s->spn / s->n0;
        for (int u = 0; u < s->n; u++) if (s->alive[u]) push(s, end + 1.0, u, c, INHIBIT);
    }
    s->t = end;
    for (int i = 0; i < s->spn; i++) s->hcount[s->sp[i].u]++;
    s->since_homeo += 1.0;
    if (s->h_eta > 0 && s->since_homeo >= s->h_period) {
        for (int u = 0; u < s->n; u++) {
            double r = s->hcount[u] / (s->since_homeo / 1000.0);
            s->hcount[u] = 0;
            if (!s->homeo[u]) continue;
            double x = s->base[u] + s->h_eta * (r - s->h_target);
            s->base[u] = x < s->h_min ? s->h_min : x > s->h_max ? s->h_max : x;
        }
        s->since_homeo = 0;
    }
    qsort(s->sp, s->spn, sizeof(Spike), by_time);
    for (int i = 0; i < s->spn; i++) {
        if (s->learn) learn_use(s, s->sp[i].t, s->sp[i].u, s->t <= s->busy_until ? 1.0 : s->idle);
        s->last[s->sp[i].u] = s->sp[i].t;
        if (i < room) { st[i] = s->sp[i].t; su[i] = s->sp[i].u; own[i] = s->sp[i].own; }
    }
    if (s->learn) {
        s->since_fade += 1.0;
        if (s->since_fade >= 50.0) {
            if (isfinite(s->tau))
                for (int u = 0; u < s->n; u++)
                    /* a born unit fades as a whole: by its links out */
                    for (int j = 0; j < s->in[u].n && !(s->by_hit && s->apart[u]); j++) {
                        int e = s->in[u].e[j];
                        double tau = s->apart[s->src[e]] ? s->tau * s->slower : s->tau;
                        s->w[e] *= exp(-s->since_fade / (tau * (1.0 + s->hold * s->use[e])));
                    }
            s->since_fade = 0;
        }
    }
    return s->spn;
}
int sim_run(Sim *s, int ms, int room, double *st, int *su, double *own) {
    int k = 0;
    for (int i = 0; i < ms; i++) {
        int got = sim_step(s, room - k, st + k, su + k, own + k);
        k += got;
        if (k > room) return -1;
    }
    return k;
}
