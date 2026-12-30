"""Each rule of experiment 12 gets its own verdict on mixing, at the level of four comparisons."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import arrival
import struck
import two


@pytest.fixture
def rules(monkeypatch):
    for name in "SCRIPT GATE RULES FIRST SEEDS JUDGED AGAINST LEVEL LESS".split():
        monkeypatch.setattr(struck, name, getattr(struck, name))
    for name in ("CONDITIONS", "FIELDS"):
        monkeypatch.setattr(two, name, getattr(two, name))
    arrival.set_up()


def test_each_rule_is_judged_against_no_rule(rules):
    ends = {"none": (0.45, 0.3), "direct1": (0.46, 0.2), "direct2": (0.3, 0.15)}
    ends |= {"moment": (0.6, 0.35), "late": (0.45, 0.3)}

    def row(i):
        r = {}
        for k, (own, other) in ends.items():
            got = {m: [0.1, 0.0, 0.2] for m in two.MEASURES}
            sway = i / 1000 * (1 + len(k))
            got |= {"own": [own + sway], "other": [other - sway], "lead": [own - other + 2 * sway]}
            r |= {f"{m}_separate_{k}": v for m, v in got.items()}
            r |= {f"passes_separate_{k}": k == "direct1", f"runaway_separate_{k}": 0}
            r |= {f"new_separate_{k}": 9}
            r |= {f"{a}_{b}_{k}": 1.0 for a in ("links", "weight", "spread") for b in struck.LINKS}
        return r

    v = struck.over_wirings([row(i) for i in range(24)])["verdict"]
    assert struck.LEVEL == pytest.approx(0.9875)
    assert v["less_mixing_direct1"] and v["direct1"]["more"] and v["general_direct1"]
    assert not v["less_mixing_direct2"]  # the own end fell too
    assert not v["less_mixing_moment"] and v["moment"]["more"] and v["timing"]["more"]
