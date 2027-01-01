"""A field whose inhibition is shared out among smaller fields, instead of one for all.

In the field used so far every spike quiets every unit alike (``inhibition`` / units, about a
millisecond later). Here each unit belongs to one small field, and ``mix[g, f]`` says how strongly,
next to that, a spike in field f quiets the units of field g: 1 everywhere is the field as it was,
spike for spike (test_pools.py). The connections, the learning rule and the self-regulation, which
every unit has of its own anyway, stay as they are. ``late`` is a second table like ``mix`` whose
inhibition comes spread out over ``late_ms`` (falling off exponentially) instead of at once; the
amount one spike gives in all is as its entry says. fast.c and field.c are not touched: the lines
are added to a copy when it is compiled, and compiling fails if the place for them is gone.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research/memory-to-memory/code"))

import chain  # noqa: E402, F401  (first: it puts the shared code on the path)

# isort: split
import base  # noqa: E402
import fast  # noqa: E402
import field  # noqa: E402
import grow  # noqa: E402
import nerve  # noqa: E402
import order  # noqa: E402
import split  # noqa: E402

HAVE = "    int pools; const int *pool; const double *mix, *lag;  /* borrowed from Python */\n"
HAVE += "    double keep, slow[16];  /* late: what is left of a field's spikes after each ms */\n"
CODE = """
/* field.c: an event per unit. fast.c: one event for all, and each unit's share put aside; it is
   delivered within the next ms, before the next share is worked out. */
void sim_pools(Sim *s, int pools, const int *pool, const double *mix, const double *late,
               double keep) {
    s->pools = pools; s->pool = pool; s->mix = mix; s->lag = late; s->keep = keep;
}
/* here[f]: spikes of field f in this ms */
static void quiet(Sim *s, double t, const int *here) {
    int any = 0;
    for (int f = 0; f < s->pools; f++) {
        any |= here[f];
        if (s->lag) {
            s->slow[f] = s->keep * s->slow[f] + (1 - s->keep) * here[f];
            any |= s->slow[f] > 1e-4;
        }
    }
    if (!any) return;
    for (int u = 0; u < s->n; u++) {
        double x = 0;
        for (int f = 0, i = s->pool[u] * s->pools; f < s->pools; f++, i++) {
            x += s->mix[i] * here[f];
            if (s->lag) x += s->lag[i] * s->slow[f];
        }
        GIVE(u, -s->inh * x / s->n)
    }
    DONE
}
"""
ONE_EACH = """
#define GIVE(u, c) if ((c) < 0) push(s, t, u, c);
#define DONE
"""
TOGETHER = """
#define GIVE(u, c) s->share[u] = (c);
#define DONE push(s, t, -1, 0);
"""
LIVE = [  # fast.c
    (grow.FIELD, HAVE + "    double share[1024];\n" + grow.FIELD),
    (grow.RUN, TOGETHER + CODE + grow.RUN),
    ("  if (k > 1) for (int j = 0;", "  if (k > 1 || s->pools) for (int j = 0;"),
    (
        "                for (int u = 0; u < s->n; u++) { all.target = u; g[k++] = all; }\n",
        """                for (int u = 0; u < s->n; u++) {
                    if (s->pools && !(s->share[u] < 0)) continue;
                    all.target = u; if (s->pools) all.cur = s->share[u];
                    g[k++] = all;
                }
""",
    ),
    ("        if (s->inh > 0 && s->spn) {\n", """        if (s->pools) {
            int by[s->pools]; memset(by, 0, sizeof by);
            for (int i = 0; i < s->spn; i++) by[s->pool[s->sp[i].u]]++;
            quiet(s, end + 1.0, by);
        } else if (s->inh > 0 && s->spn) {
"""),
]  # fmt: skip
READ = [  # field.c
    ("    double t, since_homeo;\n", "    double t, since_homeo;\n" + HAVE),
    ("/* Writes up to cap spikes", ONE_EACH + CODE + "/* Writes up to cap spikes"),
    ("        int k0 = (int)s->t, here = 0;\n", """        int k0 = (int)s->t, here = 0;
        int by[s->pools + 1]; memset(by, 0, sizeof by);
"""),
    ("                s->hcount[sp[i].u]++;\n", """                s->hcount[sp[i].u]++;
                if (s->pools) by[s->pool[sp[i].u]]++;
"""),
    ("        if (s->inh > 0 && here) {\n", """        if (s->pools) quiet(s, end + 1.0, by);
        else if (s->inh > 0 && here) {
"""),
]  # fmt: skip


def install() -> None:
    """From here on this process runs both libraries, teaching and reading, with pools."""
    if getattr(field._lib, "pools", False):
        return
    split.install([*nerve._edits(), *LIVE], "pools")
    fast._lib.grows = fast._lib.causes = fast._lib.nerves = True
    text = field.SOURCE.read_text()
    for old, new in READ:
        if text.count(old) != 1:
            raise RuntimeError(f"field.c changed, no single place for: {old!r}")
        text = text.replace(old, new)
    tag = hashlib.sha256(text.encode()).hexdigest()[:16]
    out = Path(tempfile.gettempdir()) / f"sparkbrain-pools-{os.getuid()}-{tag}.so"
    if not out.exists():
        tmp = out.with_suffix(f".{os.getpid()}")
        cmd = [os.environ.get("CC", "cc"), "-O2", "-ffp-contract=off", "-shared", "-fPIC"]
        cmd += ["-x", "c", "-", "-o", str(tmp), "-lm"]
        subprocess.run(cmd, input=text.encode(), check=True)
        tmp.replace(out)
    lib: Any = ct.CDLL(str(out))
    lib.sim_new.restype = lib.sim_clone.restype = ct.c_void_p
    lib.pools = True
    field._lib = lib


class Pools:
    def __init__(
        self,
        pool: np.ndarray,
        mix: np.ndarray,
        late: np.ndarray | None = None,
        late_ms: float = 0.0,
    ) -> None:
        """``pool``: the field of each unit. ``mix[g, f]``, ``late[g, f]``: see above."""
        self.pool = np.ascontiguousarray(pool, np.int32)
        self.mix = np.ascontiguousarray(mix, np.float64)
        self.late = None if late is None else np.ascontiguousarray(late, np.float64)
        self.keep = float(np.exp(-1 / late_ms)) if late_ms else 0.0
        k = len(self.mix)
        if len(self.pool) > 1024 or k > 16 or (self.late is not None and self.late.shape != (k, k)):
            raise ValueError("at most 1024 units in 16 fields, and late as large as mix")
        if self.mix.shape != (k, k) or self.pool.min() < 0 or self.pool.max() >= k:
            raise ValueError("mix needs one row and one column per field")

    def use(self, lib: Any, sim: Any) -> None:
        """Call before the field runs; the library reads these very arrays from then on."""
        at = (x if x is None else x.ctypes.data_as(ct.c_void_p)
              for x in (self.pool, self.mix, self.late))  # fmt: skip
        lib.sim_pools(sim, len(self.mix), *at, ct.c_double(self.keep))


def teach(
    seed: int, topology: int, taught: list[Any], pools: Pools | None, watch: Any = None
) -> tuple[Any, Any]:
    """``base.teach`` in a field with these pools. ``watch`` gets, before every stimulus, the
    connections that have grown by then; it may change ``pools.mix`` in place."""
    install()
    p = base.PHYSICS
    ref, lives = order.Field(p, 0, 1, topology), []

    def prepare(live: Any) -> None:
        grow.use(live, ref.src, ref.dst, ref.w, base.RULE[0], seed, p.width)
        nerve.use(live, base.RULE[1], seed)
        if pools:
            pools.use(live.lib, live.ptr)
        lives.append(live)
        if watch:
            inject = live.inject

            def look_first(pokes: Any) -> None:
                watch(grow.born(live))
                inject(pokes)

            live.inject = look_first

    rule = replace(order.RULE, window_ms=base.RULE[0].reach_ms)
    learned = order.train(seed, topology, taught, p, rule, prepare)
    return learned, grow.born(lives[0])


class Reader(base.Reader):
    """``base.Reader`` in a field with these pools."""

    def __init__(
        self, seed: int, topology: int, learned: Any, new: Any, branches: int, pools: Pools | None
    ) -> None:
        install()
        self.branches, self.run_ms = branches, base.RUN_MS
        total = order.WARM_MS + branches * order.BETWEEN_MS + self.run_ms
        f = self.field = order.Field(base.PHYSICS, seed, total, topology, new)
        if learned is not None:
            ends = zip(f.src, f.dst, f.w, strict=True)
            f.w = np.array([learned.get((int(s), int(t)), x) for s, t, x in ends])
            order.lib().sim_weights(f.ptr, order._d(f.w))
        if pools:
            self.pools = pools  # keeps the arrays alive
            pools.use(order.lib(), f.ptr)
        t, _ = f.run(order.WARM_MS)
        self.rate_hz = 1000 * (t > order.WARM_MS / 2).sum() / f.n / (order.WARM_MS / 2)
