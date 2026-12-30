/* The field of research/surprise-birth with one more thing: a link out of a born unit can be
 * added, or given another weight or delay, while the unit lives. */
#include "../../surprise-birth/code/grow.c"

/* The link u -> to now has this weight, and this is its full strength (what sim_hit brings
 * it back to); it is made if it was not there. ``used``: this counts as one more use. */
int sim_link(Sim *s, int u, int to, double full, double w, double delay, int used) {
    for (int j = 0; j < s->out[u].n; j++) {
        int e = s->out[u].e[j];
        if (s->dst[e] != to) continue;
        s->w[e] = w; s->w0[e] = full; s->use[e] += used;
        return 0;
    }
    int e = s->m0;
    while (e < s->m && s->src[e] >= 0) e++;
    if (e == s->cap_m) return -1;
    if (e == s->m) s->m++;
    s->src[e] = u; s->dst[e] = to; s->w[e] = w; s->w0[e] = full; s->delay[e] = delay;
    s->use[e] = 0; s->born[e] = 1;
    add(&s->out[u], e); add(&s->in[to], e);
    return 1;
}

/* What unit u says arrives this long after it fires, from now on. */
void sim_delay(Sim *s, int u, double delay) {
    for (int j = 0; j < s->out[u].n; j++) s->delay[s->out[u].e[j]] = delay;
}

/* Unit u quiets unit ``to`` this much from now on: a link that takes away (``much`` = 0: not
 * now). It does not fade by itself and goes when u goes. */
int sim_hush(Sim *s, int u, int to, double much, double delay) {
    int got = sim_link(s, u, to, -much, -much, delay, 0);
    if (got < 0) return got;
    for (int j = 0; j < s->out[u].n; j++) {
        int e = s->out[u].e[j];
        if (s->dst[e] == to) { s->delay[e] = delay; s->use[e] = 1e9; }
    }
    return got;
}
