"""A set passes on once: to the columns of the stimulus right after its birth, and never again."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import base  # first: it puts the shared code on the path

# isort: split
import made
import pairs
import two

PLAIN = dict(vars(made)), pairs.Sets
import birth  # noqa: E402 (importing it changes made and pairs; each test here gets that, others not)
import once  # noqa: E402

BORN = {k: v for k, v in vars(made).items() if v is not PLAIN[0].get(k)}
vars(made).update(PLAIN[0])
pairs.Sets = PLAIN[1]

TOP = 571
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
WAYS = base.orders("shared", "X")
TAUGHT = [base.stroke("".join(w), AT) for w in WAYS]


@pytest.fixture(autouse=True)
def as_in_the_experiment(monkeypatch):
    monkeypatch.setattr(pairs, "Sets", once.Once)
    for name, value in BORN.items():
        monkeypatch.setattr(made, name, value)


@pytest.mark.parametrize("kind", ["pair", "now"])
def test_a_set_passes_on_once_to_what_came_next(kind, monkeypatch):
    assert pairs.Sets is once.Once
    tie, out = once.Once.tie, []

    def spy(self, a, b, w, delay, ear=False):
        if not ear:
            out.append((int(a), int(b), self.live.t))
        tie(self, a, b, w, delay, ear)

    monkeypatch.setattr(once.Once, "tie", spy)
    taught = [TAUGHT[k] for k in base.turns(4)]
    _, _, cells, whence = pairs.teach(4, TOP, taught, pairs.Pairs(kind))
    step = made.origin(whence, WAYS, AT)
    # hearing both, one set per way; hearing the present only, the first set answers to both ways
    assert len({tuple(s) for s in step if s[1] == 1}) == (2 if kind == "pair" else 1)
    for row, (way, k) in zip(cells, step, strict=True):
        mine = [x for x in out if x[0] in row]
        if k == 1:  # born at the middle: its own end came next
            zone = base.zone(AT[WAYS[int(way)][-1]])
            assert {(a, b) for a, b, _ in mine} == {(a, b) for a in row for b in zone if a != b}
            assert len(mine) == len(set(mine)) and len({x[2] for x in mine}) == 1
        elif k == 2:  # born at an end: nothing came within the time
            assert not mine


def test_the_lines_are_those_of_the_plan():
    assert made.KINDS == birth.KINDS and made.JUDGED == birth.JUDGED
    assert made.LEVEL == pytest.approx(1 - 0.05 / 3)
    assert (made.FIRST, made.NEEDED, made.SEEDS) == (4900, 64, (9870, 9876))
