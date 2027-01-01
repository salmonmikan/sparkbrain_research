"""Experiment 3: what is taught, and the lines."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import chain  # first: it puts the shared code on the path

# isort: split
import three


def test_each_comparison_turns_one_memory_round():
    a = chain.lessons("turns", "X", 3)
    assert {x: a.count(x) for x in set(a)} == dict.fromkeys(
        ("AM", "MB", "BE", "CN", "ND", "DF"), 20
    )
    for arm, steps in (("back", ("BE", "DF")), ("gap", ("MB", "ND"))):
        b = chain.lessons(arm, "X", 3)
        for x, y in zip(a, b, strict=True):
            assert y == (x[::-1] if x in steps else x)


def row(start=0.0, back=0.0, gap=0.0, cut=0.0):
    names = [f"{k}_{a}_{r}" for k in three.WHAT for a in three.ARMS for r in three.READS]
    out = {k: [0.1, 0, 0] for k in names} | {f"new_{a}": 1.0 for a in three.ARMS}
    out |= {f"lead_{a}_{r}": [0.0, 0, 0] for a in three.ARMS for r in three.READS}
    for r in ("start", "else_first", "else_second"):
        out[f"lead_turns_{r}"] = [start, 0, 0]
    out["lead_turns_cut_second"] = [cut, 0, 0]
    return out | {"lead_back_start": [back, 0, 0], "lead_gap_start": [gap, 0, 0]}


def test_lines():
    noise = np.random.default_rng(0).normal(0, 0.01, 64)
    yes = three.over_wirings([row(0.2 + x) for x in noise])["verdict"]
    assert all(yes.values()) and tuple(yes) == three.JUDGED
    few = three.over_wirings([row(0.5 if i < 40 else -0.01) for i in range(64)])
    assert few["lead_turns_start"][1] > 0 and not few["verdict"]["reaches"]
    past = three.over_wirings([row(0.2 + x, gap=0.2, cut=0.2) for x in noise])["verdict"]
    assert past == dict(yes) | {"by_direction": False, "through_second": False}
