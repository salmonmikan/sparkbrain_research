"""One life read after every change: what is taught, and that reading does not disturb it."""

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
import often  # noqa: E402

BORN = {k: v for k, v in vars(made).items() if v is not PLAIN[0].get(k)}
vars(made).update(PLAIN[0])
pairs.Sets, pairs.teach = PLAIN[1:]

TOP, SEED = 571, 4
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
FIRST, LATER = (
    [base.stroke("".join(w), AT) for w in base.orders("shared", pair)] for pair in ("X", "Y")
)


@pytest.fixture(autouse=True)
def as_in_the_experiment(monkeypatch):
    monkeypatch.setattr(pairs, "Sets", often.Watched)
    monkeypatch.setattr(pairs, "teach", often._plain)
    monkeypatch.setattr(changed, "_later", LATER)
    monkeypatch.setattr(often.let_go.LetGo, "how", "move")
    for name, value in BORN.items():
        monkeypatch.setattr(made, name, value)


def taught():
    return [FIRST[k] for k in base.turns(SEED)]


def test_the_orders_take_turns_and_each_change_is_longer():
    first, n = taught(), len(base.turns(SEED))
    given = often.lessons(SEED, first, 3)
    assert given[:n] == first and len(given) == n * (1 + 3 * often.TIMES)
    for part, orders in enumerate((LATER, FIRST, LATER)):
        lo = n * (1 + part * often.TIMES)
        mine = given[lo : lo + n * often.TIMES]
        assert [mine.count(w) for w in orders] == [n * often.TIMES // 2] * 2


def test_reading_leaves_the_field_as_it_is(monkeypatch):
    monkeypatch.setattr(often, "CHANGES", 2)
    monkeypatch.setattr(often, "TIMES", 1)
    rule = pairs.Pairs("pair")
    kept = often.grown(SEED, TOP, taught(), rule)
    assert len(kept) == 3 and often.Watched.parts is None

    class Rests(often.Parts):
        def keep(self):
            self.live.run(often.order.REST_MS)

    given = often.lessons(SEED, taught(), 2)
    often.Watched.parts = parts = Rests(given, len(taught()), len(taught()))
    learned, new, cells, whence = pairs.teach(SEED, TOP, parts, rule)
    often.Watched.parts = None
    # pairs.teach itself rests once more at the end, so what was kept last is a rest younger
    assert np.array_equal(kept[-1][2], cells) and np.array_equal(kept[-1][3], whence)
    assert np.array_equal(kept[-1][1][:, :2], new[:, :2])
    old = np.array([kept[-1][0][k] for k in learned])
    assert np.abs(old - np.array(list(learned.values()))).max() < 0.05
    # the first part is the life before the change, and later parts are not the same object
    assert not np.array_equal(old, np.array([kept[0][0][k] for k in learned]))


@pytest.mark.parametrize("how", ["move", "keep"])
def test_a_life_is_lived_once_and_read_after_each_part(how, monkeypatch):
    lived, read = [], []
    parts = [f"part {n}" for n in range(often.CHANGES + 1)]
    monkeypatch.setattr(often, "grown", lambda *a: lived.append(a) or parts)
    monkeypatch.setattr(changed, "life", lambda a: read.append(pairs.teach(1, 2, [], None)))
    often.life((SEED, (how, "X"), TOP, None, AT))
    assert len(lived) == 1 and read == [f"part {n}" for n in often.READ[how]]
    assert often.let_go.LetGo.how == how and pairs.teach is often._plain


def test_the_verdict_reads_the_lines():
    def rows(late, keep):
        lead = dict.fromkeys(often.KINDS, 0.1) | {"move1": -0.06, "move5": late, "keep5": keep}
        lead |= {"keep4": 0.12}
        out = []
        for wiring in np.linspace(-0.01, 0.01, 6):
            row = {}
            for k, v in lead.items():
                row |= {f"lead_{p}_{k}": [v + wiring, 0, 0] for p in made.POKES}
            out.append(row)
        return out

    good = often.over_wirings(rows(-0.07, 0.11))["verdict"]
    assert good == dict.fromkeys(often.JUDGED, True)
    dull = often.over_wirings(rows(0.05, 0.11))["verdict"]
    assert not dull["follows"] and not dull["no_worse"] and dull["swings"]
    assert not often.over_wirings(rows(-0.07, -0.09))["verdict"]["by_letting_go"]


def test_the_plan_of_experiment_6():
    assert (BORN["FIRST"], BORN["NEEDED"], BORN["SEEDS"]) == (15260, 64, (9890, 9896))
    assert " -lt 64 " in (Path(__file__).parent / "exp6.sh").read_text()
    assert often.LEVEL == pytest.approx(0.9875) and often.MARGIN == 0.05
