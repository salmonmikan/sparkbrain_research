"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp8.py"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp7  # noqa: E402

# isort: split
import exp6  # noqa: E402
import exp8  # noqa: E402
import numpy as np  # noqa: E402
from exp5 import FIRST, START  # noqa: E402
from near import SPLIT  # noqa: E402


def short(monkeypatch: Any) -> None:
    turns = exp7.turns
    monkeypatch.setattr(exp7, "SLOTS", START + 24)
    monkeypatch.setattr(exp7, "TRIES", 1)
    monkeypatch.setattr(exp7, "turns", lambda p, s: turns(p, s)[: START + 24])


def links(life: Any) -> dict[tuple[int, int], float]:
    s = life.g.state()
    every = zip(s["src"], s["dst"], s["w"], strict=True)  # a link that is gone has a source of -1
    return {(int(a), int(b)): float(w) for a, b, w in every if a >= 0}


def lived(monkeypatch: Any, arm: str) -> tuple[Any, dict[str, Any]]:
    short(monkeypatch)
    lives: list[Any] = []

    def kept(*a: Any) -> Any:
        lives.append(exp8.build(*a))
        return lives[-1]

    row = exp7.job((7, arm, 900, "add"), kept)
    return lives[0], row


def test_holding_back_all_is_the_life_of_experiment_six(monkeypatch: Any) -> None:
    _, new = lived(monkeypatch, "all")
    old = exp7.job((7, "proven", 900, "add"), exp6.build)
    assert new["held"] == 1.0
    assert all(new[k] == v for k, v in old.items() if k not in ("arm", "seconds"))


def test_whom_each_arm_holds_back(monkeypatch: Any) -> None:
    for arm in exp8.ARMS:
        life, _ = lived(monkeypatch, arm)
        g, born = life.g, list(life.at)
        between = {k for k, w in links(life).items() if min(k) >= SPLIT and w < 0}
        assert {(b, a) for a, b in between} == between  # both ways
        cue = {u: g.entries[u].source[~g.entries[u].side] for u in born}
        want = {
            (a, b) for a in born for b in born
            if a != b and (arm == "all" or (arm == "alike" and g.alike(cue[a], b)))
        }  # fmt: skip
        assert {k for k in between if set(k) <= set(born)} == want
        if arm == "alike":
            assert 0 < len(want) < len(born) * (len(born) - 1)


def test_cuts_take_away_only_what_they_say(monkeypatch: Any) -> None:
    life, _ = lived(monkeypatch, "all")
    firsts = {str(i) for i in range(FIRST)}
    mine = {u for u, x in life.at.items() if x.label in firsts}
    others = set(life.at) - mine
    assert mine and others
    was = links(life)
    for what in exp8.CUTS:
        now = links(type("Copy", (), {"g": exp8.cut(life, what)}))
        gone = {k for k, w in was.items() if w != 0 and now.get(k, 0.0) == 0}
        assert all(now[k] == was[k] for k in now if k not in gone)
        held = {(a, b) for a, b in was if a in others and b in mine}
        push = {(a, b) for a, b in was if a in others and b < SPLIT}
        both = {k for k in was if set(k) & others}
        want = {"as_is": set(), "unheld": held, "quiet": push, "unheld+quiet": held | push}
        assert gone == {k for k in want.get(what, both) if was[k] != 0}
    assert np.all(np.array(list(links(life).values())) == np.array(list(was.values())))
