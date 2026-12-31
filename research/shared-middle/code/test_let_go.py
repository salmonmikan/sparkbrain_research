"""A set lets go of its target after three misses in a row at its own cue, not before."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import base  # first: it puts the shared code on the path

# isort: split
import made
import pairs
import two

PLAIN = dict(vars(made)), pairs.Sets, pairs.teach
import changed  # noqa: E402 (importing these changes made and pairs; each test here gets that)
import let_go  # noqa: E402
import relearn  # noqa: E402, F401

BORN = {k: v for k, v in vars(made).items() if v is not PLAIN[0].get(k)}
vars(made).update(PLAIN[0])
pairs.Sets, pairs.teach = PLAIN[1:]

TOP = 571
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
FIRST, LATER = base.orders("shared", "X"), base.orders("shared", "Y")
CHANGE = base.order.TRAIN_SETTLE_MS + len(base.turns(4)) * base.order.EVERY_MS


@pytest.fixture
def field(monkeypatch):
    kept = []

    class Seen(let_go.LetGo):
        def __post_init__(self):
            super().__post_init__()
            kept.append(self)

    monkeypatch.setattr(pairs, "Sets", Seen)
    monkeypatch.setattr(changed, "LONG", [1])

    def run(how, first=FIRST, later=LATER):
        monkeypatch.setattr(let_go.LetGo, "how", how)
        changed._later[:] = [base.stroke("".join(w), AT) for w in later]
        taught = [base.stroke("".join(w), AT) for w in first]
        got = changed.teach(4, TOP, [taught[k] for k in base.turns(4)], pairs.Pairs("pair"))
        return got, kept[-1]

    return run


def test_without_letting_go_it_is_the_rule_of_once(field, monkeypatch):
    got, _ = field("keep")
    monkeypatch.setattr(pairs, "Sets", let_go.once.Once)
    changed._later[:] = [base.stroke("".join(w), AT) for w in LATER]
    taught = [base.stroke("".join(w), AT) for w in FIRST]
    plain = changed.teach(4, TOP, [taught[k] for k in base.turns(4)], pairs.Pairs("pair"))
    assert got[0] == plain[0]
    assert all(np.array_equal(a, b) for a, b in zip(got[1:], plain[1:], strict=True))


def test_nothing_is_let_go_where_nothing_changes(field):
    _, sets = field("move", later=FIRST)
    assert not sets.log and sum(p is not None for p in sets.target.values()) >= 2


def test_after_the_change_the_old_target_is_let_go(field):
    (_, new, cells, whence), sets = field("move")
    assert sets.log and min(t for t, _ in sets.log) > CHANGE
    step = {int(c[0]): s for c, s in zip(cells, made.origin(whence, FIRST, AT), strict=True)}
    for _, k in sets.log:
        way, at = (int(x) for x in step[k])
        old, now = (base.zone(AT[w[-1]]) for w in (FIRST[way], LATER[way]))
        row = next(c for c in cells if c[0] == k)
        mine = new[np.isin(new[:, 0], row)]
        assert at == 1 and sets.target[k] == AT[LATER[way][-1]]
        assert not mine[np.isin(mine[:, 1], old), 2].sum()
        assert mine[np.isin(mine[:, 1], now), 2].sum() > 0


def test_the_lines_are_those_of_the_plan():
    assert BORN["KINDS"] == ("before", "keep", "move") and relearn.LONG == 4
    assert BORN["LEVEL"] == pytest.approx(1 - 0.05 / 3)
    assert (BORN["FIRST"], BORN["NEEDED"], BORN["SEEDS"]) == (15100, 48, (9880, 9886))
