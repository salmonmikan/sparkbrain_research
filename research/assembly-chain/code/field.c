/* The same field as sparkbrain.runtime.LiveField (v0.4 field + reverberation physics, no
 * learning) in C, so that thousands of branches fit in minutes. Cut down from
 * research/use-dependent-forgetting/code/fast.c; new here: every spike is written out, and
 * connections can be cut in a copy. Spike-for-spike identical to the Python runtime
 * (test_field.py, Python 3.12+ whose sum() is compensated; csum does the same).
 * Built on demand by field.py. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef struct { double t; long c; int target; double cur; } Ev;
typedef struct { double t; int u; } Spike;
typedef struct {
    int n, m;
    double inh, homeo_eta, homeo_target, homeo_period, homeo_min, homeo_max, fat_inc, fat_tau, nk_cur;
    double *pot, *base, *adapt, *refr, *upd, *hcount, *w, *delay;
    int *dst, *out_ptr;          /* connections sorted by source, then (delay, target) */
    Ev *q; int qn, qcap; long counter;
    double t, since_homeo;
    int nk_ms; const int *nk_ptr, *nk_unit; const double *nk_t; /* borrowed from Python */
} Sim;

static void *dup_(const void *p, size_t b) { void *q = malloc(b ? b : 1); memcpy(q, p, b); return q; }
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
static void csum(CS *a, double x) {
    double t = a->hi + x;
    if (fabs(a->hi) >= fabs(x)) a->lo += (a->hi - t) + x; else a->lo += (x - t) + a->hi;
    a->hi = t;
}
static double cget(CS a) { return a.lo != 0.0 && isfinite(a.lo) ? a.hi + a.lo : a.hi; }

Sim *sim_new(int n, int m, const double *phys, const double *base, const int *out_ptr,
             const int *dst, const double *w, const double *delay,
             int nk_ms, const int *nk_ptr, const int *nk_unit, const double *nk_t) {
    Sim *s = calloc(1, sizeof(Sim));
    s->n = n; s->m = m;
    s->inh = phys[0]; s->homeo_eta = phys[1]; s->homeo_target = phys[2]; s->homeo_period = phys[3];
    s->homeo_min = phys[4]; s->homeo_max = phys[5]; s->fat_inc = phys[6]; s->fat_tau = phys[7];
    s->nk_cur = phys[8];
    s->pot = calloc(n, 8); s->adapt = calloc(n, 8); s->refr = calloc(n, 8); s->upd = calloc(n, 8);
    s->hcount = calloc(n, 8); s->base = dup_(base, 8 * n);
    s->dst = dup_(dst, 4 * m); s->w = dup_(w, 8 * m); s->delay = dup_(delay, 8 * m);
    s->out_ptr = dup_(out_ptr, 4 * (n + 1));
    s->nk_ms = nk_ms; s->nk_ptr = nk_ptr; s->nk_unit = nk_unit; s->nk_t = nk_t;
    s->qcap = 1 << 12; s->q = malloc(sizeof(Ev) * s->qcap);
    return s;
}
Sim *sim_clone(const Sim *o) {
    Sim *s = dup_(o, sizeof(Sim));
    int n = o->n, m = o->m;
#define D(f, b) s->f = dup_(o->f, b)
    D(pot, 8*n); D(base, 8*n); D(adapt, 8*n); D(refr, 8*n); D(upd, 8*n); D(hcount, 8*n);
    D(w, 8*m); D(delay, 8*m); D(dst, 4*m); D(out_ptr, 4*(n+1));
#undef D
    s->q = malloc(sizeof(Ev) * o->qcap); memcpy(s->q, o->q, sizeof(Ev) * o->qn);
    return s;
}
void sim_free(Sim *s) {
    free(s->pot); free(s->base); free(s->adapt); free(s->refr); free(s->upd); free(s->hcount);
    free(s->w); free(s->delay); free(s->dst); free(s->out_ptr); free(s->q); free(s);
}
/* use another drawing of the noise from now on (index 0 of the arrays = field time 0) */
void sim_noise(Sim *s, int nk_ms, const int *p, const int *u, const double *t) {
    s->nk_ms = nk_ms; s->nk_ptr = p; s->nk_unit = u; s->nk_t = t;
}
void sim_fatigue(Sim *s, double per_spike) { s->fat_inc = per_spike; }
void sim_weights(Sim *s, const double *w) { memcpy(s->w, w, 8 * s->m); }
void sim_inject(Sim *s, int k, const double *off, const int *unit, const double *cur) {
    for (int i = 0; i < k; i++) push(s, s->t + off[i], unit[i], cur[i]);
}

static int by_target(const void *a, const void *b) {
    const Ev *x = a, *y = b;
    if (x->target != y->target) return x->target < y->target ? -1 : 1;
    return x->c < y->c ? -1 : x->c > y->c;
}
static int deliver(Sim *s, double t, Ev *g, int k, Spike *sp) {
    int ns = 0;
    qsort(g, k, sizeof(Ev), by_target);
    for (int a = 0; a < k;) {
        int u = g[a].target, b = a;
        CS p = {0, 0}, q = {0, 0};
        for (; b < k && g[b].target == u; b++) {
            csum(&p, g[b].cur > 0 ? g[b].cur : 0.0); csum(&q, -g[b].cur > 0 ? -g[b].cur : 0.0);
        }
        a = b;
        double el = t - s->upd[u];
        if (el > 0) { s->pot[u] *= exp(-el / 18.0); s->adapt[u] *= exp(-el / s->fat_tau); s->upd[u] = t; }
        double net = cget(p) - cget(q);
        if (t < s->refr[u]) { s->pot[u] += net < 0 ? net : 0.0; continue; }
        s->pot[u] += net;
        if (s->pot[u] + 1e-12 < s->base[u] + (s->adapt[u] > 0 ? s->adapt[u] : 0.0)) continue;
        s->pot[u] = 0; s->adapt[u] += s->fat_inc; s->refr[u] = t + 3.0;
        sp[ns].t = t; sp[ns++].u = u;
        for (int j = s->out_ptr[u]; j < s->out_ptr[u + 1]; j++)
            if (s->w[j] != 0.0) push(s, t + s->delay[j], s->dst[j], s->w[j]);
    }
    return ns;
}

/* Writes up to cap spikes (time, unit); returns how many there were, or -1 on overflow. */
int sim_run(Sim *s, int ms, int cap, double *out_t, int *out_u) {
    int gcap = 1024, total = 0;
    Ev *g = malloc(sizeof(Ev) * gcap);
    Spike *sp = malloc(sizeof(Spike) * s->n);
    for (int step = 0; step < ms; step++) {
        int k0 = (int)s->t, here = 0;
        for (int j = s->nk_ptr[k0]; j < s->nk_ptr[k0 + 1]; j++) push(s, s->nk_t[j], s->nk_unit[j], s->nk_cur);
        double end = s->t + 1.0;
        while (s->qn && s->q[0].t <= end) {
            double t = s->q[0].t; int k = 0;
            while (s->qn && s->q[0].t == t) {
                if (k == gcap) { gcap *= 2; g = realloc(g, sizeof(Ev) * gcap); }
                g[k++] = pop(s);
            }
            int ns = deliver(s, t, g, k, sp);
            for (int i = 0; i < ns; i++) {
                if (total + 1 > cap) { free(g); free(sp); return -1; }
                out_t[total] = sp[i].t; out_u[total++] = sp[i].u;
                s->hcount[sp[i].u]++;
            }
            here += ns;
        }
        if (s->inh > 0 && here) {
            double c = -s->inh * here / s->n;
            for (int u = 0; u < s->n; u++) push(s, end + 1.0, u, c);
        }
        s->t = end;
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
    }
    free(g); free(sp);
    return total;
}
