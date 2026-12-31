"""Checks of topped.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_topped.py
"""

import numpy as np
import pytest
import topped

fill = topped.fill

KEYS = ("clean", "both", "up", "mixed", "own")
GROUPS = [np.arange(10 * i, 10 * i + 10) for i in range(6)]
PATHS = [[GROUPS[0], GROUPS[1], GROUPS[2]], [GROUPS[3], GROUPS[4], GROUPS[5]]]


def field() -> dict[tuple[int, int], float]:
    """Every unit of 0..199 gets eight exciting connections from anywhere."""
    rng = np.random.default_rng(0)
    return {
        (int(s), t): 0.5
        for t in range(200)
        for s in rng.choice(np.setdiff1d(np.arange(200), [t]), 8, replace=False)
    }


def gets(have: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    return fill.passed_on(have, [a, b])[0]


@pytest.mark.parametrize("kind", topped.MODES)
def test_what_is_put_in(kind: str) -> None:
    old, new = field(), np.zeros((0, 4))
    before = fill.links(old, new)
    kept, more, put = topped.top_up(kind, old, new, PATHS, np.random.default_rng(1))
    after = fill.links(kept, more)
    total = [np.bincount(x[:, 1].astype(int), x[:, 2], 200) for x in (before, after)]
    assert np.allclose(*total)  # no unit gets more in all
    assert len({(int(s), int(t)) for s, t, _ in after}) == len(after) == len(before) + put
    steps = [step for p in PATHS for step in zip(p, p[1:], strict=False)]
    ahead = [gets(after, a, b) - gets(before, a, b) for a, b in steps]
    back = [gets(after, b, a) - gets(before, b, a) for a, b in steps]
    assert (min(ahead) > 0.2) == (kind in ("filled", "little", "bare"))
    assert (min(back) > 0.2) == (kind == "backward")
    assert (put == 0) == (kind == "learned")


def test_elsewhere_puts_in_as_many() -> None:
    old, new = field(), np.zeros((0, 4))
    n = [topped.top_up(k, old, new, PATHS, np.random.default_rng(1))[2] for k in topped.MODES[1:3]]
    assert n[0] == n[1]


@pytest.mark.parametrize(
    ("filled", "elsewhere", "cause", "half"),
    [(0.9, 0.1, "yes", "yes"), (0.3, 0.1, "yes", "no"), (0.9, 0.9, "not shown", "yes")],
)
def test_answer(filled: float, elsewhere: float, cause: str, half: str) -> None:
    fixed = {f"{k}_{m}": 0.1 for k in KEYS for m in topped.MODES}
    rows = [
        {"runaway": 0} | fixed | {"clean_filled": filled + w, "clean_elsewhere": elsewhere}
        for w in 0.02 * np.array([1, -1] * 8)
    ]
    found = topped.over_wirings(rows)["verdict"]
    assert (found["cause"], found["half"]) == (cause, half)
    assert found["bare"] == "more"  # does not enter "cause"
