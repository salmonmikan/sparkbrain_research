"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp11.py"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp11  # noqa: E402

# isort: split
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from contest import Contest, Contesting  # noqa: E402
from exp1 import TRIES  # noqa: E402
from exp5 import FIRST, KINDS, SLOTS  # noqa: E402
from exp10 import twins  # noqa: E402
from narrow import Entry, Narrow  # noqa: E402
from near import clean  # noqa: E402
from proven import Prove  # noqa: E402


def test_whose_twin_is_whose() -> None:
    pairs = {"none": set(), "often": {(0, 2), (1, 3)}, "rare": {(0, 1), (2, 3)}}
    for seed in range(100):
        for mates in exp11.MATES:
            cues, _ = exp11.world(mates, seed)
            got = {
                (i, j) for i in range(FIRST) for j in range(i + 1, FIRST) if twins(cues[i], cues[j])
            }
            assert got == pairs[mates]
        assert set(exp11.world("often", seed)[0]) == set(exp11.world("rare", seed)[0])


def test_two_come_seven_times_as_often() -> None:
    order = exp11.timetable(5)
    assert [order.count(i) for i in range(FIRST)] == [630, 630, 90, 90]
    assert len(order) == SLOTS
    for i in range(0, SLOTS, exp11.ROUND):
        assert {order[i : i + exp11.ROUND].count(j) for j in exp11.RARE} == {1}


def test_reader_counts_on_the_often_one() -> None:
    cues = [(1, 6, 11), (3, 8, 12), (1, 6, 14), (0, 5, 9)]
    sure = exp11.reader(cues, [(0, clean((1, 6))), (2, clean((1, 6))), (2, clean((1, 6, 14)))])
    assert sure[0] == pytest.approx(7 / 8, abs=0.05)
    assert sure[1] == pytest.approx(1 / 8, abs=0.05)
    assert sure[2] == 1.0


def unit(beaten: bool) -> tuple[Any, Entry]:
    life = object.__new__(Contesting)
    life.prove, life.full = Prove(most=20.0), Narrow(down=0.25, up=0.5)
    life.narrow, life.contest = life.full, Contest(0.25)
    life.taken, life.whole, life.moved, life.beaten = [], 0, 0, beaten
    now = np.array([1.0, 1.0, 1.0, 0.5])
    e = Entry(np.arange(4), np.zeros(4), now.copy(), now, np.array([0, 0, 0, 1], bool), wrong=1)
    return life, e


def test_weight_moves_only_when_another_was_right() -> None:
    used = np.array([1, 1, 0, 0], bool)
    life, e = unit(beaten=True)
    life.lose(e, used)
    assert e.now.tolist() == pytest.approx([0.75, 0.75, 1 + 1 / 3, 0.5 + 1 / 6])
    assert e.now.sum() == pytest.approx(3.5) and life.moved == 1
    life, e = unit(beaten=False)
    life.lose(e, used)
    assert e.now.tolist() == pytest.approx([0.75, 0.75, 1.0, 0.5]) and life.moved == 0
    life, e = unit(beaten=True)
    life.lose(e, np.ones(4, bool))  # nothing was missing, so there is nowhere to move it
    assert e.now.sum() == pytest.approx(3.5 * 0.75) and life.moved == 0


def test_beaten_means_another_announced_what_came() -> None:
    def spark(target: tuple[int, ...], fired: float, unit: int) -> Any:
        return SimpleNamespace(target=np.array(target), fired=[fired], delay=[20.0], unit=unit)

    for second, says in (((4, 5, 6), True), ((4, 8, 9), False)):
        life, e = unit(beaten=False)
        life.at = {1: spark((7, 8, 9), 80.0, 1), 2: spark(second, 80.0, 2)}
        life.verdicts, life.recent = [0, 0], []
        life.g = SimpleNamespace(
            t=100.0, entries={1: e, 2: unit(False)[1]}, enter=lambda u: None,
            fan=SimpleNamespace(echo=0.0),
        )  # fmt: skip
        life.settle(np.array([4, 5, 6]))
        assert life.beaten is says
        assert life.verdicts == ([1, 1] if says else [0, 2])


def test_lives_differ_only_in_the_arm(monkeypatch: Any) -> None:
    monkeypatch.setattr(exp11, "SLOTS", 160)
    monkeypatch.setattr(exp11, "AT", (40, 160))
    monkeypatch.setattr(exp11, "LATE", (160,))
    rows = {a: exp11.job((3, a, 900, "often")) for a in exp11.ARMS}
    cap, still, shift = (rows[a] for a in ("cap", "open", "shift"))
    assert cap["cues"] == still["cues"] == shift["cues"] and cap["sure"] == shift["sure"]
    assert {x for k in still["kept"] for x in k[1:3] if x is not None} == {1.0}
    assert cap["moved"] == still["moved"] == 0 < shift["moved"]


def test_measure_counts_by_hand() -> None:
    cues = [(1, 6, 11), (3, 8, 12), (1, 6, 14), (3, 8, 15)]
    hits = {0: [TRIES, 0, 0, 0], 1: [0, TRIES, 0, 0]}
    hits |= {2: [TRIES, 0, TRIES // 2, 0], 3: [0, 0, 0, TRIES]}
    row = {
        "arm": "cap", "mates": "often", "topology": 1, "seed": 1, "cues": cues,
        "sure": [1.0] * (FIRST * len(KINDS)), "moved": 0,
        "asked": [[a, i, k, hits[i]] for a in exp11.AT for i in range(FIRST) for k in KINDS],
        "kept": [[0, 0.5, 1.5, 3, 1], [1, 1.0, None, 0, 2]],
        "alive": [2], "births": [], "hz": [1, 2], "verdicts": [3, 3],
    }  # fmt: skip
    q = exp11.measure(row)
    assert q["often_clean_right_late"] == 1.0 and q["often_clean_near_late"] == 0.0
    assert q["rare_clean_right_late"] == pytest.approx(0.75)
    assert q["rare_clean_near_late"] == pytest.approx(0.5)
    assert q["rare_clean_swallowed_late"] == pytest.approx(0.5)
    assert q["behind"] == pytest.approx(0.5)
    assert (q["often_kept_shared"], q["often_kept_alone"]) == (0.75, 1.5)
    assert "rare_kept_shared" not in q
    other = row | {"kept": [[2, 0.2, 1.0, 1, 1]], "topology": 2}
    s = exp11.summed([row, other])["cap_often"]  # one wiring without such a unit: left out
    assert "rare_kept_shared" not in s and s["rare_clean_near_late"][0] == pytest.approx(0.5)


def test_what_was_run_can_be_written_down() -> None:
    todo = [(5, arm, 621, mates) for mates, arm in exp11.CELLS]
    config = json.loads(json.dumps(exp11.configured("all", todo)))
    assert config["wirings"] == [621]
    assert config["arms"]["shift"]["narrow"] == config["arms"]["cap"]["narrow"]
    assert config["arms"]["shift"]["contest"] == {"move": 0.25}
    assert "contest" not in config["arms"]["cap"]
