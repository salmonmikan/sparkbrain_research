"""Exceptions mixed in: what is taught, which rule each kind lives by, and the lines."""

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
import often  # noqa: E402 (importing these changes made, pairs and often; put back below)

OFTEN = dict(vars(often))
import except_now  # noqa: E402
import exceptions  # noqa: E402

BORN = {k: v for k, v in vars(made).items() if v is not PLAIN[0].get(k)}
READ = often.READ
vars(made).update(PLAIN[0])
vars(often).update(OFTEN)
pairs.Sets, pairs.teach = PLAIN[1:]
for name in ("often", "except_now", "exceptions"):  # test_often.py imports often anew
    del sys.modules[name]

SEED = 4
AT = dict(zip(two.NAMES, (1, 18, 38, 12, 25, 30), strict=True))
FIRST, LATER = (
    [base.stroke("".join(w), AT) for w in base.orders("shared", pair)] for pair in ("X", "Y")
)


def given(monkeypatch, share):
    monkeypatch.setattr(except_now.changed, "_later", LATER)
    monkeypatch.setattr(except_now, "MIXED", [share])
    return except_now.lessons(SEED, [FIRST[k] for k in base.turns(SEED)], 2)


def test_without_exceptions_each_part_has_one_kind_of_order(monkeypatch):
    out, n = given(monkeypatch, 0.0), len(base.turns(SEED))
    assert len(out) == n * (1 + 2 * often.TIMES)
    for part, orders in enumerate((FIRST, LATER)):
        mine = out[n * (1 + part * often.TIMES) :][: n * often.TIMES]
        assert [mine.count(w) for w in orders] == [n * often.TIMES // 2] * 2


def test_an_exception_changes_only_what_follows(monkeypatch):
    plain, odd, n = given(monkeypatch, 0.0), given(monkeypatch, 0.2), len(base.turns(SEED))
    assert odd[:n] == plain[:n]  # the first teaching has none
    swapped = {str(a): b for x, y in ((FIRST, LATER), (LATER, FIRST)) for a, b in zip(x, y)}  # noqa: B905
    other = [i for i, (a, b) in enumerate(zip(plain, odd, strict=True)) if a != b]
    assert all(odd[i] == swapped[str(plain[i])] for i in other)
    assert 0.1 < len(other) / (len(odd) - n) < 0.3
    more = given(monkeypatch, 0.4)
    assert all(more[i] == odd[i] for i in other)  # the same turns, and further ones


@pytest.mark.parametrize("kind", ["move", "movex", "keepx"])
def test_each_kind_has_its_rule_and_its_share(kind, monkeypatch):
    lived, read = [], []
    monkeypatch.setattr(often, "READ", READ)
    monkeypatch.setattr(often, "grown", lambda *a: lived.append(except_now.MIXED[0]) or "abc")
    monkeypatch.setattr(except_now.changed, "life", lambda a: read.append(pairs.teach(1, 2, [], 0)))
    except_now.life((SEED, (kind, "X"), 1, None, AT))
    assert lived == [0.2 if kind[-1] == "x" else 0] and read == ["b", "c"]  # one life, both parts
    assert often.let_go.LetGo.how == kind.rstrip("x")


def test_the_verdict_reads_the_lines():
    def rows(**lead):
        base_ = {"move1": 0.2, "move2": -0.05, "movex1": 0.18, "movex2": -0.04}
        lead = base_ | {"keepx1": 0.19, "keepx2": 0.18} | lead
        spread = np.linspace(-0.01, 0.01, 6)
        return [
            {f"lead_{p}_{k}": [v + w, 0, 0] for k, v in lead.items() for p in made.POKES}
            for w in spread
        ]

    def verdict(**lead):
        return exceptions.over_wirings(rows(**lead))["verdict"]

    assert verdict() == dict.fromkeys(exceptions.JUDGED, True)
    assert not verdict(movex1=0.1)["loses_little"] and verdict(movex1=0.1)["holds"]
    assert not verdict(movex2=0.01)["follows"] and verdict(movex2=0.01)["by_letting_go"]
    assert not verdict(keepx2=-0.1)["by_letting_go"]


def test_the_plan_of_experiment_7():
    assert (BORN["FIRST"], BORN["NEEDED"], BORN["SEEDS"]) == (15360, 64, (9900, 9906))
    assert set(READ) == {"move", "movex", "keepx"} and except_now.SHARE["movex"] == 0.2
    assert " -lt 64 " in (Path(__file__).parent / "exp7.sh").read_text()
    assert exceptions.LEVEL == pytest.approx(0.9875) and exceptions.MARGIN == 0.05
