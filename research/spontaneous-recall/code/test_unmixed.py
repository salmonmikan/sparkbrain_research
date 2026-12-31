"""Checks of unmixed.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_unmixed.py
"""

import numpy as np
import pytest
import topped
import unmixed
import unmixed_where
from late import two

KEYS = ("clean", "both", "up", "mixed", "own")


def rows(clean, up, spread=0.02):
    wobble = spread * np.array([1, -1] * 8)
    fixed = {f"{k}_{m}": 0.1 for k in KEYS for m in unmixed.MODES}
    return [{"runaway": 0} | fixed | {"clean_two": clean + w, "up_two": up + w} for w in wobble]


@pytest.mark.parametrize(
    ("clean", "up", "spread", "verdict"),
    [
        (0.3, 0.3, 0.02, {"clean": "more", "up": "more"}),
        (0.1, 0.3, 0.02, {"clean": "no_more", "up": "more"}),
        (0.1, 0.1, 0.4, {"clean": "open", "up": "open"}),
    ],
)
def test_answer(clean, up, spread, verdict):
    found = unmixed.over_wirings(rows(clean, up, spread))
    assert found["verdict"] == verdict and found["answer"] == verdict["clean"]
    assert not found["in_half_the_fields"]


def test_half_the_fields_is_seen():
    assert unmixed.over_wirings(rows(0.7, 0.7))["in_half_the_fields"]


def test_both_and_mixed_are_counted_from_the_runs():
    """Two lives of X under each rule; in the first both orders run, in the second a mixed one."""
    n, quiet = 2, 60_000
    arms, name = unmixed.ARMS, two.NAMES.index
    free = []
    for x, (pair, _) in enumerate(arms):
        for k in range(10):
            for j, names in enumerate(two.orders("separate", pair)):
                t = 5000 * k + 2500 * j
                free += [(x, 0, name(p), t + 20 * i) for i, p in enumerate(names)]
            a, m, b = two.orders("separate", pair)[0]
            other = "D" if b == "B" else "B"
            free += [(x, 1, name(p), 5000 * k + 20 * i) for i, p in enumerate((a, m, other))]
    raw = {
        "free": np.array(free, np.uint32),
        "seeds": np.arange(n),
        "quiet_ms": np.array(quiet),
    }
    own, mixed = unmixed.late.per_minute(raw, arms)
    assert (own[:, 0] == 10).all() and (own[:, 1] == 0).all()
    assert (mixed[:, 0] == 0).all() and (mixed[:, 1, 0] == 10).all()


def test_the_rule_grows_fewer_links():
    at = {p: 40 * i for i, p in enumerate(two.NAMES)}
    owner = np.full(48 * 8, -1)
    for j, s in enumerate(at.values()):
        owner[s : s + two.SIZE] = j
    links = {}
    for mode in unmixed.MODES:
        got = unmixed.life((5600, ("X", mode), 320, owner, list(range(6)), at, 1000, 0))
        links[mode], along = got[1][3], got[1][2]
        assert 0 < along <= 1
    assert 0 < links["two"] < links["none"] / 2


def test_where_tells_coming_up_from_mixing():
    """Under "two" twice as many fields have both orders; the same share of them is mixed."""
    clean, mixed, silent = ([10, 10], [0, 0]), ([10, 10], [9, 0]), ([0, 10], [0, 0])
    kinds = {"none": [clean, mixed] + [silent] * 6, "two": [clean, mixed] * 2 + [silent] * 4}
    one = {m: tuple(np.array([f[i] for f in k], float) for i in (0, 1)) for m, k in kinds.items()}
    found = unmixed_where.look([one] * 4)
    assert (found["both_none"], found["both_two"]) == (0.25, 0.5)
    assert found["clean_among_both_none"] == found["clean_among_both_two"] == 0.5
    assert found["wirings_clean"] == [4, 0, 0] and found["clean_at_1.0_over_none"][0] == 0.25


def test_where_keeps_a_kind_apart_from_the_difference_to_it():
    """In topped.py the pairs bear the names of kinds."""
    kinds = {m: ([10.0, 0.0], [0.0, 0.0]) for m in topped.MODES} | {"filled": ([10, 10], [0, 0])}
    one = {m: tuple(np.array([x], float) for x in k) for m, k in kinds.items()}
    found = unmixed_where.look([one] * 4, topped)
    assert (found["one_unmixed_bare"], found["one_unmixed_filled"]) == (0.5, 1.0)
    assert found["one_unmixed_over_bare"][0] == 0.5
