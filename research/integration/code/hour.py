"""Experiment 2: left alone for an hour, twice, do the order and the rule both last, and is a
rule that changed in between relearned?

    python research/integration/code/hour.py --out DIR [--first 11501] [--need 48] [--jobs 4]
    python research/integration/code/hour.py --out DIR --across RUN [--rerun]

As both.py (experiment 1), with other arms, times and lines: ../notes/exp2_plan_20261231.md.
"""

from __future__ import annotations

from typing import Any

import both
import pair

LONG = {"noise": True, "fire": True, "held": True}
ARMS = {
    "kept": pair.Arm(**LONG),
    "silent": pair.Arm(**LONG, replay=False),
    "fading": pair.Arm(noise=True, fire=True),
    "as_is": pair.Arm(),
}
SKIP = {"silent": ("taught",), "fading": ("taught",)}
PLAN = pair.Plan(alone_s=3600, new=(32,), again_s=3600)
PAIRS = {
    "order_1h": ("order", "alone", "kept", "silent"),
    "rule_1h": ("new_first", "alone", "kept", "silent"),
    "rule_2h": ("new_first", "again", "kept", "silent"),
    "order_2h": ("order", "again", "kept", "silent"),
    "mark": ("new_first", "again", "kept", "fading"),
    "as_cells": ("new_first", "alone", "kept", "as_is"),
    "price": ("order", "new32", "kept", "as_is"),
}


def no_more(_: dict[str, Any]) -> dict[str, float]:
    return {}


def verdict(out: dict[str, Any]) -> dict[str, bool]:
    met = {
        "order_1h": out["order_1h"][1] > 0,
        "rule_1h": out["new_first_alone_kept"][2] < 0.5 and out["rule_1h"][2] < 0,
        "relearned": out["new_first_new32_kept"][1] > 0.5,
        "rule_2h": out["new_first_again_kept"][1] > 0.5 and out["rule_2h"][1] > 0,
        "order_2h": out["order_2h"][1] > 0,
    }
    return met | {
        "all": all(met.values()),
        "old_rule_returns": out["mark"][1] > 0,
        "needs_cells": out["as_cells"][2] < 0,
        "order_gains": out["price"][1] > 0,
        "order_loses": out["price"][2] < 0,
    }


EXP2 = both.Setup(
    name="hour.py",
    arms=ARMS,
    skip=SKIP,
    plan=PLAN,
    pairs=PAIRS,
    first=11501,
    need=48,
    lives=1,
    verdict=verdict,
    more=no_more,
)

if __name__ == "__main__":
    both.main(EXP2, __doc__)
