"""Experiment 13 judges the two rules that nobody tells where the stimulus landed."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import felt
import struck
import two


@pytest.fixture
def rules(monkeypatch):
    for name in "SCRIPT GATE RULES FIRST SEEDS JUDGED AGAINST LEVEL LESS".split():
        monkeypatch.setattr(struck, name, getattr(struck, name))
    for name in ("CONDITIONS", "FIELDS", "NEEDED"):
        monkeypatch.setattr(two, name, getattr(two, name))
    felt.set_up()


def test_each_rule_is_judged_against_no_rule(rules):
    ends = {"none": (0.45, 0.3), "direct": (0.46, 0.2), "one": (0.3, 0.15)}
    ends |= {"two": (0.46, 0.2), "alone": (0.45, 0.28)}

    def row(i):
        r = {}
        for k, (own, other) in ends.items():
            sway = i / 1000 * (1 + len(k))
            r |= {f"{m}_separate_{k}": [0.1, 0.0, 0.2] for m in two.MEASURES}
            got = {"own": own + sway, "other": other - sway, "lead": own - other + 2 * sway}
            r |= {f"{m}_separate_{k}": [v] for m, v in got.items()}
            r |= {f"passes_separate_{k}": k == "two", f"runaway_separate_{k}": 0}
            r |= {f"new_separate_{k}": 9}
            r |= {f"{a}_{b}_{k}": 1.0 for a in ("links", "weight", "spread") for b in struck.LINKS}
        return r

    v = struck.over_wirings([row(i) for i in range(32)])["verdict"]
    assert two.NEEDED == 32 and struck.LEVEL == pytest.approx(1 - 0.05 / 3)
    assert v["less_mixing_two"] and v["general_two"] and v["signal"]["more"]
    assert not v["less_mixing_one"]  # the own end fell too
    assert "direct" not in v and "alone" not in v  # reference only
