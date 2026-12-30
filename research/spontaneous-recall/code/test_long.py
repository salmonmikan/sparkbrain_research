"""Checks of long.py that need no long run.

python -m pytest research/spontaneous-recall/code/test_long.py
"""

import long
import numpy as np
import pytest
import stay
from late import two, two_recall


def rows(start, end):
    keys = ("up", "own", "clean")
    return [
        {"runaway": 0} | {f"{k}_start": a for k in keys} | {f"{k}_long": b for k in keys}
        for a, b in zip(start, end, strict=True)
    ]


@pytest.mark.parametrize(
    ("gap", "spread", "answer"),
    [(0.0, 0.05, "stays"), (0.05, 0.02, "loses_little"), (0.3, 0.05, "loses"), (0.05, 0.4, "open")],
)
def test_answer(gap, spread, answer):
    wobble = spread * np.array([1, -1] * 8)
    found = long.over_wirings(rows(0.5 + wobble, np.full(16, 0.5 - gap)))
    assert found["answer"] == answer


def test_a_copy_leaves_the_field_alone_and_errors_are_seen():
    box = [1]
    assert long.aside(lambda: box.append(2) or box) == [1, 2]
    assert box == [1]
    with pytest.raises(RuntimeError):
        long.aside(lambda: 1 / 0)


def test_the_field_at_the_start_is_the_one_of_experiment_6():
    """Without a wait both ages are the same field, and it is taught as in stay.teach."""
    at = {p: 40 * i for i, p in enumerate(two.NAMES)}
    owner = np.full(48 * 8, -1)
    for j, s in enumerate(at.values()):
        owner[s : s + two.SIZE] = j
    got = long.life((5600, 320, owner, list(range(6)), at, 1000, 0))
    for arm in two.PAIRS:
        a, b = (got[long.ARMS.index((arm, m))] for m in long.MODES)
        assert (a[0] == b[0]).all() and a[1] == b[1] and (a[2] == b[2]).all()
    places = {p: range(s, s + two.SIZE) for p, s in at.items()}
    _, new, _ = stay.teach(5600, "X", "yields", 320, places, 0)
    assert got[long.ARMS.index(("X", "start"))][1][3] == len(new)
    assert len(two_recall.cycles("X", 5600, places)) == 40
