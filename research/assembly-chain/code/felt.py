"""Two taught orders: can a unit tell by itself where new connections should grow?

    python research/assembly-chain/code/felt.py --out DIR --topology 570
    python research/assembly-chain/code/felt.py --out DIR --check       # recompute from raw
    python research/assembly-chain/code/felt.py --out DIR --across ROOT # all wirings in ROOT

struck.py with other rules. ``direct`` is told which units were poked (caused.py; direct1 of
arrival.py). The others are not (nerve.py): ``one`` counts a pair if, right after the signal
"something came in", the later unit had input from a receptor over a connection that was there from
the start; ``two`` wants input from two receptors at once; ``alone`` is ``two`` without the
signal. Lines: ../notes/exp13_plan_20261231.md.
"""

from __future__ import annotations

from typing import Any

import amount  # noqa: F401  (first: it puts the shared field code on the path)
import caused
import grow
import nerve
import struck
import two

FIRST, NEEDED, SEEDS = 570, 32, (1852, 1868)
RULES: dict[str, Any] = {
    "none": (grow.Growth(), caused.Caused("all", kept=True)),  # counts every pair, as before
    "direct": (grow.Growth(need=1.0), caused.Caused("target", kept=True)),
    "one": (grow.Growth(need=1.0), nerve.Nerve()),
    "two": (grow.Growth(need=1.0), nerve.Nerve(lines=2)),
    "alone": (grow.Growth(need=1.0), nerve.Nerve(lines=2, signal=False)),
}
JUDGED = {k: (k, "none") for k in ("one", "two")} | {"signal": ("two", "alone")}


class Gate:
    """The library that knows nerves also knows causes, so every condition runs on the same."""

    install = staticmethod(nerve.install)

    @staticmethod
    def use(live: Any, c: Any, seed: int) -> None:
        (nerve if isinstance(c, nerve.Nerve) else caused).use(live, c, seed)


def set_up() -> None:
    struck.SCRIPT, struck.GATE, struck.RULES = "felt.py", Gate, RULES
    struck.FIRST, struck.SEEDS, two.NEEDED = FIRST, SEEDS, NEEDED
    struck.JUDGED = JUDGED
    told = {"direct": ("direct", "none"), "alone": ("alone", "none"), "told": ("two", "direct")}
    struck.AGAINST = JUDGED | told  # the last three for reference
    struck.LEVEL = 1 - 0.05 / len(JUDGED)
    struck.LESS = {f"less_mixing_{k}": k for k in ("one", "two")}
    two.CONDITIONS = [("separate", p, k) for k in RULES for p in two.PAIRS]
    two.FIELDS = [("separate", k) for k in RULES]


if __name__ == "__main__":
    set_up()
    struck.main()
