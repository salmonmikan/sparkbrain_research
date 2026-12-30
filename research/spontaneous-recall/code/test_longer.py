"""Checks of longer.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_longer.py
"""

import longer
import numpy as np
import pytest
import unmixed
from late import two

KEYS = ("clean", "both", "up", "mixed", "own")


@pytest.mark.parametrize(
    ("short", "long", "two_long", "spread", "verdict"),
    [
        (0.1, 0.2, 0.3, 0.02, {"rule": "more", "length": "more"}),
        (0.1, 0.2, 0.1, 0.02, {"rule": "less", "length": "more"}),
        (0.1, 0.1, 0.1, 0.02, {"rule": "no_more", "length": "no_more"}),
        (0.1, 0.1, 0.1, 0.4, {"rule": "open", "length": "open"}),
    ],
)
def test_answer(short, long, two_long, spread, verdict):
    wobble = spread * np.array([1, -1] * 8)
    fixed = {f"{k}_{m}": 0.1 for k in KEYS for m in longer.MODES}
    rows = [
        {"runaway": 0} | fixed
        | {"clean_none_short": short, "clean_none_long": long + w, "clean_two_long": two_long - w}
        for w in wobble
    ]  # fmt: skip
    found = longer.over_wirings(rows)
    assert found["verdict"] == verdict and found["answer"] == verdict["rule"]
    assert found["in_half_the_fields"] == []


def test_only_the_length_differs(monkeypatch):
    """Each arm is taught by its rule for its length, and the usual length is put back."""
    seen = []

    def noted(args):
        seen.append((args[1], two.CYCLES))

    monkeypatch.setattr(unmixed, "life", noted)
    for arm in longer.ARMS[:3]:
        longer.life((1, arm, 320))
    assert seen == [(("X", "none"), 20), (("X", "none"), 80), (("X", "two"), 80)]
    assert two.CYCLES == 20
