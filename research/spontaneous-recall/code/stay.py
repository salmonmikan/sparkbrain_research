"""Does a field that counts its own firing as use stay a field that can be taught?

    python research/spontaneous-recall/code/stay.py --out DIR --topology 9700
    python research/spontaneous-recall/code/stay.py --out DIR --check       # from raw
    python research/spontaneous-recall/code/stay.py --out DIR --across ROOT # all wirings

Two orders are taught as in experiment 2, right away ("early") or after WAIT_MS without any
input. In the rule so far, firing without input does not count as use, so the connections fade
while the field waits ("late"). Here it also counts a tenth ("some") or in full ("used"). Use does
two things in this rule: a used connection fades more slowly, and it gives way less when others
grow and the unit's cap on its input is reached. In "yields" the field's own firing counts in full
for the first, and not at all for the second.
Reading as in late.py: a fresh field with these connections, no learning, 60 s without input.
Lines: ../notes/exp6_plan_20261231.md.
"""

from __future__ import annotations

import dataclasses
import sys
from typing import Any

import cue
import late
import numpy as np
import recall
from late import PHYSICS, SETTLE_MS, amount, grow, grown, order, split, two, two_recall

FIRST, NEEDED, SEEDS = 9700, 24, (1900, 1906)
WAIT_MS = 60_000
COUNTED = {"early": 0.0, "late": 0.0, "some": 0.1, "used": 1.0, "yields": 1.0}
MODES = tuple(COUNTED)
ABOUT = ("hz", "_", "left", "links")
ARMS = [(p, m) for p in two.PAIRS for m in MODES]

# how much of a connection's use came without input; giving way then leaves that part out
START = "void sim_apart(Sim *s) { s->own = calloc(s->m, 8); }\n"
FIELD = "    int kind;                 /* 0 none"
OWN = "    double *own;              /* use that came without input; NULL: not kept apart */\n"
COUNT = "s->use[e] += used * part; changed = 1;"
SHARE = "share += s->w[e] / (1.0 + s->hold * s->use[e]); }"
GIVE = "double part = s->w[e] / (1.0 + s->hold * s->use[e]), give = over * part / share;"
HELD = "(s->own ? s->use[e] - s->own[e] : s->use[e])"
APART = [
    (FIELD, OWN + FIELD),
    (COUNT, COUNT + " if (!busy && s->own) s->own[e] += used * part;"),
    (SHARE, SHARE.replace("s->use[e]", HELD)),
    (GIVE, GIVE.replace("s->use[e]", HELD)),
    (grow.END, "    free(s->own);\n" + grow.END),
]


def install() -> None:
    """The library of recall.py, which can also keep apart the use that came without input."""
    edits = [(old, START + new) if old == grow.RUN else (old, new) for old, new in recall.edits()]
    split.install(edits + APART, "keeps_apart")
    split.fast._lib.grows = split.fast._lib.logs_spikes = True


def teach(
    seed: int, arm: str, mode: str, topology: int, places: Any, wait: int
) -> tuple[Any, np.ndarray, float]:
    """Old weights and new links one second after the teaching; and the share of the old weights
    that was left just before it."""
    install()
    ref = order.Field(PHYSICS, 0, 1, topology)
    slots = two_recall.cycles(arm, seed, places)
    total = order.TRAIN_SETTLE_MS + wait + len(slots) * order.EVERY_MS + order.REST_MS
    mech = order.UsePlasticity(dataclasses.replace(grown.WIDE, idle_use=COUNTED[mode]))
    live = order.FastLive(PHYSICS, 1_000_000 + seed, mech, total, topology)
    grow.use(live, ref.src, ref.dst, ref.w, two.GROWTH["grow"], seed, PHYSICS.width)
    if mode == "yields":
        live.lib.sim_apart(live.ptr)
    links = zip(ref.src, ref.dst, ref.w, strict=True)
    keys = sorted((int(s), int(t)) for s, t, w in links if w > 0)
    first = live._get()[0][: len(keys)].sum()
    live.run(order.TRAIN_SETTLE_MS)
    if mode != "early":
        live.run(wait)
    left = float(live._get()[0][: len(keys)].sum() / first)
    for pokes in slots:
        live.inject(pokes)
        live.run(order.EVERY_MS)
    live.run(order.REST_MS)
    old = dict(zip(keys, live._get()[0][: len(keys)].copy(), strict=True))
    return old, grow.born(live).copy(), left


def life(args: tuple[Any, ...]) -> tuple[Any, ...]:
    """As late.life; in place of the links that came during the wait, the weight left after it."""
    seed, (arm, mode), topology, owner, who, at, quiet, wait = args
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    groups = [np.flatnonzero(owner == j) for j in who]
    old, new, left = teach(seed, arm, mode, topology, places, wait)
    f = cue.held(topology, 7_000_000 + seed, SETTLE_MS + quiet, old, new)
    link = cue.links(f, groups)
    free, high = cue.free(f, groups, quiet)
    return free, [*high, left, len(new)], link


# ---------------------------------------------------------------- the lines of the plan

LEVEL, LITTLE = 1 - 0.05 / 4, 0.1
JUDGED = {
    "early_over_late": ("early", "late"),
    "used_over_late": ("used", "late"),
    "yields_over_late": ("yields", "late"),
    "yields_over_used": ("yields", "used"),
}


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean over wirings with a t interval, and the answer."""

    def col(k: str) -> np.ndarray:
        return np.array([r[k] for r in rows], float)

    skip = ("topology", "usable", "at", "place_assembly", "runaway")
    out: dict[str, Any] = {"wirings": len(rows), "runaway": int(col("runaway").sum())}
    out |= {k: amount.interval(col(k), LEVEL) for k in rows[0] if k not in skip}
    verdict = {}
    for name, (a, b) in JUDGED.items():
        found = out[name] = amount.interval(col(f"up_{a}") - col(f"up_{b}"), LEVEL)
        verdict[name] = "yes" if found[1] > 0 else "no" if found[2] < LITTLE else "open"
    for mode in ("some", "used", "yields"):
        gap = col("up_early") - col(f"up_{mode}")
        out[f"early_over_{mode}"] = amount.interval(gap, LEVEL)
    out["some_over_late"] = amount.interval(col("up_some") - col("up_late"), LEVEL)
    early, used, yields, better = verdict.values()
    if early != "yes":
        answer = "no_loss" if early == "no" else "open"
    elif used == "yes":
        answer = "stays_better_yielding" if better == "yes" else "stays"
    elif yields == better == "yes":
        answer = "stiff" if used == "no" else "yielding_does_it"
    elif used == yields == "no":
        answer = "lost"
    else:
        answer = "open"
    return out | {"verdict": verdict, "answer": answer}


if __name__ == "__main__":
    late.main(sys.modules[__name__])
