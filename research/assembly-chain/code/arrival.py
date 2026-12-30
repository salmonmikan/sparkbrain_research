"""Two taught orders: is it enough for the field to know only *that* something came in?

    python research/assembly-chain/code/arrival.py --out DIR --topology 540
    python research/assembly-chain/code/arrival.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/arrival.py --out DIR --across ROOT # all wirings in ROOT

struck.py with other rules. ``direct1`` and ``direct2``: a pair counts for growth only if the
stimulus caused its later firing directly (caused.py, with every poke remembered), once or twice.
``moment``: the field gets one signal, "something came in", and counts every pair whose later
firing falls within 3 ms of it, whichever unit it is (moment.py). ``late`` opens as long, 20 ms
too late. Lines: ../notes/exp12_plan_20261231.md.
"""

from __future__ import annotations

from typing import Any

import amount  # noqa: F401  (first: it puts the shared field code on the path)
import caused
import grow
import moment
import struck
import two

FIRST, SEEDS = 540, (1836, 1852)
RULES: dict[str, Any] = {
    "none": (grow.Growth(), caused.Caused("all", kept=True)),  # counts every pair, as before
    "direct1": (grow.Growth(need=1.0), caused.Caused("target", kept=True)),
    "direct2": (grow.Growth(need=2.0), caused.Caused("target", kept=True)),
    "moment": (grow.Growth(need=1.0), moment.Moment(open_ms=3.0)),
    "late": (grow.Growth(need=1.0), moment.Moment(open_ms=3.0, after_ms=20.0)),
}
JUDGED = {k: (k, "none") for k in ("direct1", "direct2", "moment")} | {"timing": ("moment", "late")}


class Gate:
    """The library that knows moments also knows causes, so every condition runs on the same."""

    install = staticmethod(moment.install)

    @staticmethod
    def use(live: Any, c: Any, seed: int) -> None:
        (moment if isinstance(c, moment.Moment) else caused).use(live, c, seed)


def set_up() -> None:
    struck.SCRIPT, struck.GATE, struck.RULES = "arrival.py", Gate, RULES
    struck.FIRST, struck.SEEDS = FIRST, SEEDS
    struck.JUDGED = JUDGED
    struck.AGAINST = JUDGED | {"where": ("direct1", "moment")}
    struck.LEVEL = 1 - 0.05 / len(JUDGED)
    struck.LESS = {f"less_mixing_{k}": k for k in ("direct1", "direct2", "moment")}
    two.CONDITIONS = [("separate", p, k) for k in RULES for p in two.PAIRS]
    two.FIELDS = [("separate", k) for k in RULES]


if __name__ == "__main__":
    set_up()
    struck.main()
