/* The field of research/surprise-birth with one more thing: the links into a born unit can be
 * given another weight while it lives. */
#include "grow.c"

/* Every link from ``from`` into unit u has this weight from now on. */
void sim_enter(Sim *s, int u, int from, double w) {
    for (int j = 0; j < s->in[u].n; j++) {
        int e = s->in[u].e[j];
        if (s->src[e] == from) s->w[e] = s->w0[e] = w;
    }
}
