"""The use-dependent rule with two caps on what comes into a unit, instead of one.

fast.c (theme use-dependent-forgetting) keeps the total weight into each unit at or below its
starting total. ``use(live, inside)`` keeps the links marked inside and the others each
below their own starting total, so that one kind can no longer grow at the other's cost.
Nothing else changes: a life that never calls it is spike-for-spike and weight-for-weight what
fast.c gives (test_split.py). fast.c itself stays as it is; the few lines are added to a copy
when the library is compiled, and compiling fails if the place for them is gone.
"""

from __future__ import annotations

import ctypes as ct
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import fast
import numpy as np

KEEP = """
/* the same as the end of learn_use, but for the links of one side only */
static void keep_side(Sim *s, int u, int side) {
    int a = s->in_ptr[u], b = s->in_ptr[u + 1];
    double tot = 0, was = 0;
    for (int j = a; j < b; j++) {
        int e = s->in_idx[j];
        if (s->side[e] == side) { tot += s->w[e]; was += s->w0[e]; }
    }
    double over = tot - s->room[side] * was;
    for (int pass = 0; pass < b - a && over > 1e-12; pass++) {
        double share = 0, left = over;
        for (int j = a; j < b; j++) {
            int e = s->in_idx[j];
            if (s->side[e] == side) share += s->w[e] / (1.0 + s->hold * s->use[e]);
        }
        if (share <= 0) return;
        for (int j = a; j < b; j++) {
            int e = s->in_idx[j];
            if (s->side[e] != side) continue;
            double part = s->w[e] / (1.0 + s->hold * s->use[e]), give = over * part / share;
            if (s->w[e] < give) give = s->w[e];
            s->w[e] -= give; left -= give; s->given[e] += give;
        }
        over = left;
    }
}
void sim_side(Sim *s, const int *side, double room0, double room1) {
    s->side = side; s->room[0] = room0; s->room[1] = room1;
}
"""
FIELD = "    int kind;                 /* 0 none"
RULE = "static void learn_use("
CAP = "    double tot = 0;\n    for (int j = a; j < b; j++) tot += s->w[s->in_idx[j]];\n"
SIDES = """    const int *side;          /* per connection 0 or 1; NULL: one cap for both */
    double room[2];           /* cap of a side over where it starts */
"""
TWO = "    if (s->side) { keep_side(s, u, 0); keep_side(s, u, 1); return; }\n"
EDITS = [
    (FIELD, SIDES + FIELD),
    (RULE, KEEP + RULE),
    (CAP, TWO + CAP),
]


def source(edits: list[tuple[str, str]] = EDITS) -> str:
    text = fast.SOURCE.read_text()
    for old, new in edits:
        if text.count(old) != 1:
            raise RuntimeError(f"fast.c changed, no single place for: {old!r}")
        text = text.replace(old, new)
    return text


def install(edits: list[tuple[str, str]] = EDITS, mark: str = "two_caps") -> None:
    """From here on this process runs ``FastLive`` on the library that knows both caps
    (or whatever else ``edits`` adds to a copy of fast.c)."""
    if getattr(fast._lib, mark, False):
        return
    text = source(edits)
    tag = hashlib.sha256(text.encode()).hexdigest()[:16]
    out = Path(tempfile.gettempdir()) / f"sparkbrain-split-{os.getuid()}-{tag}.so"
    if not out.exists():
        tmp = out.with_suffix(f".{os.getpid()}")
        cmd = [os.environ.get("CC", "cc"), "-O2", "-ffp-contract=off", "-shared", "-fPIC"]
        cmd += ["-x", "c", "-", "-o", str(tmp), "-lm"]
        subprocess.run(cmd, input=text.encode(), check=True)
        tmp.replace(out)
    lib: Any = ct.CDLL(str(out))
    lib.sim_new.restype = lib.sim_clone.restype = ct.c_void_p
    setattr(lib, mark, True)
    fast._lib = lib


def use(live: Any, inside: np.ndarray, room: tuple[float, float] = (1.0, 1.0)) -> None:
    """``inside``: per learnable connection, in the order of ``live.pick``. ``room``: how far the
    others and the inside ones may go, as a multiple of where they start. Call at the start."""
    if not getattr(live.lib, "two_caps", False):
        raise RuntimeError("call split.install() before the field is made")
    side = np.zeros(live.m, np.int32)
    side[live.pick] = inside
    live.side = side  # the library reads this very array for as long as the life runs
    live.lib.sim_side(live.ptr, side.ctypes.data_as(ct.c_void_p), *map(ct.c_double, room))
