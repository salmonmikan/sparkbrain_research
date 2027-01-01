"""The shares and the lines of experiment 1, from made-up firing."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import alone

# isort: split
import chain
import exp1


def made_up(*seen: str) -> np.ndarray:
    """(pair, life, poke, branch, place, 2): after every start, the places with these names (as if
    A had been poked) come on at 50 ms."""
    out = np.full((2, 1, len(alone.POKES), 4, 8, 2), alone.NEVER, np.uint8)
    for k, pair in enumerate(chain.PAIRS):
        both = chain.ways(pair)
        for w, x in zip(both, both[::-1], strict=True):
            to = dict(zip("AMBE" + "CNDF", [*w, *x], strict=True))
            for s in seen:
                out[k, :, alone.POKES.index(w[0]), :, chain.NAMES.index(to[s])] = 50
    return out


def test_each_case_is_told_apart_and_they_add_up():
    cases = {"MB": "right", "MD": "wrong", "MBD": "both", "M": "nothing", "BE": "no_first"}
    for seen, case in cases.items():
        got = exp1.measure(made_up(*seen))
        assert got[case] == 1 and sum(got[k] for k in exp1.CASES) == 1
    got = exp1.measure(made_up("M", "B", "E"))
    assert (got["own"], got["other"], got["lead"], got["first"]) == (1, 0, 1, 1)
    assert exp1.measure(made_up("E"), "none")["own"] == 0


def test_lines():
    rng = np.random.default_rng(0)

    def row(**right: float) -> dict[str, dict[str, float]]:
        keys = (*exp1.MEASURES, "unpoked", "rate", "new")
        rows = {a: dict.fromkeys(keys, 0.1) | {"right": v} for a, v in right.items()}
        for x in rows.values():
            x["right"] += rng.normal(0, 0.05)
        return rows

    rows = [row(one=0.2, weak=0.2, foe4=0.3, odd4=0.3) for _ in range(64)]
    assert exp1.over_wirings(rows)["verdict"] == {
        "narrows": True,
        "by_rival": False,
        "not_just_weaker": True,
        "reaches": True,
    }
    for r in rows[:17]:
        r["foe4"]["lead"] = -0.01
    assert not exp1.over_wirings(rows)["verdict"]["reaches"]  # 47 of 64
