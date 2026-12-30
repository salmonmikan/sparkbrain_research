"""Use does two things in the rule: a used link fades more slowly, and it gives way less when
others grow and a unit's cap on its input is reached. What if the field's own firing counted
only for the first?

    python research/replay-consolidation/code/give.py --out DIR --topology 9301
    python research/replay-consolidation/code/give.py --out DIR --check       # from raw
    python research/replay-consolidation/code/give.py --out DIR --across ROOT # all wirings
    ... --across ROOT --rerun   # run every wiring of ROOT again (into DIR), then combine those

As over.py: one order, 20 minutes alone, then silence or the opposite order. "c" counts for both
as so far, "f" for fading only; the number is the strength in hundredths of what firing during
input counts (which always counts for both). Lines: ../notes/exp4_plan_*.md.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import keep
import numpy as np
import over
from grown import WIDE
from keep import grow, split
from over import STAGES

FIRST, NEEDED = 9301, 64
COUNTS = {"c0": 0.0, "c10": 0.1, "f03": 0.03, "f10": 0.1, "f100": 1.0}
KINDS = ("c0", "c10", "f10")  # the small try had all of COUNTS
LEVEL = 1 - 0.05 / 4
# name -> what is read, when, and the difference between which two
PAIRS = {
    "hold": (*over.JUDGE["hold"], "f10", "c0"),
    "relief": (*over.JUDGE["cost"], "f10", "c10"),
    "cost": (*over.JUDGE["cost"], "f10", "c0"),
    "pushed": ("first", over.JUDGED, "f10", "c10"),
}

# s->own: how much of a link's use came without input; giving way then leaves that part out.
# (The same edits as in stay.py of ../../spontaneous-recall, experiment 6.)
START = "void sim_apart(Sim *s) { s->own = calloc(s->m, 8); }\n"
FIELD = "    int kind;                 /* 0 none"
OWN = "    double *own;              /* use that came without input; NULL: not kept apart */\n"
COUNT = "s->use[e] += used * part; changed = 1;"
SHARE = "share += s->w[e] / (1.0 + s->hold * s->use[e]); }"
GIVE = "double part = s->w[e] / (1.0 + s->hold * s->use[e]), give = over * part / share;"
HELD = "(s->own ? s->use[e] - s->own[e] : s->use[e])"


def install() -> None:
    """The library of keep.py, which can also keep apart the use that came without input."""
    edits = [(o, n.replace(keep.RUN, START + keep.RUN)) for o, n in keep.edits()]
    edits += [
        (FIELD, OWN + FIELD),
        (COUNT, COUNT + " if (!busy && s->own) s->own[e] += used * part;"),
        (SHARE, SHARE.replace("s->use[e]", HELD)),
        (GIVE, GIVE.replace("s->use[e]", HELD)),
        (grow.END, "    free(s->own);\n" + grow.END),
    ]
    split.install(edits, "keeps_apart")
    split.fast._lib.hears = split.fast._lib.grows = split.fast._lib.logs_spikes = True


def lived(seed: int, arm: str, topology: int, physics: Any, kind: str, more_ms: int) -> Any:
    """As over.lived."""
    wait = over.WAIT_S * 1000
    live = keep.teach(seed, arm, topology, physics, wait + over.WAKE_MS + more_ms)[0]
    if kind[0] == "f":
        live.lib.sim_apart(live.ptr)
    live.switch(dataclasses.replace(WIDE, idle_use=COUNTS[kind]))
    live.run(wait)
    live.switch(WIDE)
    live.run(over.WAKE_MS)
    return live


def life(args: tuple[Any, ...]) -> tuple[np.ndarray, np.ndarray]:
    install()
    return over.life(args, KINDS, lived)


def collect(seeds: list[int], topology: int, jobs: int, times: tuple[int, ...]) -> dict[str, Any]:
    if len(times) != len(STAGES):
        raise ValueError("here these only number the STAGES")
    return keep.collect(seeds, topology, jobs, times, life)


def summarise(raw: dict[str, Any], topology: int) -> dict[str, Any]:
    return over.summarise(raw, topology, KINDS, PAIRS)


def over_wirings(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The lines of the plan."""
    out = keep.means(rows, PAIRS, LEVEL)
    said = {k: out[k][1] > 0 for k in ("hold", "relief")}
    said |= {"free": out["cost"][1] > -over.FREE, "pushed": out["pushed"][2] < 0}
    helps = said["hold"] and said["relief"]
    out["verdict"] = said | {"answer": "open" if not helps else "both" if said["free"] else "eased"}
    return out


def main() -> None:
    config = {"times_s": range(len(STAGES)), "stages": STAGES, "kinds": KINDS, "counts": COUNTS}
    config |= {"level": LEVEL, "wait_s": over.WAIT_S, "silent_s": over.SILENT_S}
    told = collect, summarise, over_wirings, NEEDED
    keep.run("give.py", __doc__, FIRST, [1812, 1816], config, *told)


if __name__ == "__main__":
    main()
