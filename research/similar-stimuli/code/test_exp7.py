"""Hand-run checks: python -m pytest research/similar-stimuli/code/test_exp7.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import exp7  # noqa: E402
from exp5 import ALL, FIRST, SLOTS, START  # noqa: E402


def test_the_five_lives_differ_only_as_planned() -> None:
    for seed in (1, 2, 3):
        t = {p: exp7.turns(p, seed) for p in exp7.PARTS}
        assert all(len(x) == SLOTS for x in t.values())
        assert all(x[:START] == t["few"][:START] for x in t.values())  # the same start
        own = {p: [i if i is not None and i < FIRST else None for i, _ in x] for p, x in t.items()}
        assert own["thin"] == own["add"] == own["fifth"]  # the first four: as rarely, same turns
        assert own["crowd"] == own["few"] and None not in own["few"]  # as often, same turns
        late = [i if i is not None and i >= FIRST else None for i, _ in t["add"]]
        assert [j for _, j in t["crowd"]] == late  # the others: in the same turns
        assert not any(j is not None for p in ("few", "add", "thin", "fifth") for _, j in t[p])
        assert {i for i, _ in t["thin"]} == {None, *range(FIRST)}
        assert {i for i, _ in t["fifth"]} == set(range(FIRST + 1))
        assert {i for i, _ in t["add"]} == set(range(ALL))


def test_same_clock_and_same_comings(monkeypatch: object) -> None:
    """A short life of each kind: a turn takes as long, empty, full or with one in between."""
    slots = START + 24
    monkeypatch.setattr(exp7, "SLOTS", slots)  # type: ignore[attr-defined]
    monkeypatch.setattr(exp7, "TRIES", 1)  # type: ignore[attr-defined]
    turns = exp7.turns
    monkeypatch.setattr(exp7, "turns", lambda p, s: turns(p, s)[:slots])  # type: ignore[attr-defined]
    rows = {p: exp7.job((7, "proven", 900, p)) for p in exp7.PARTS}
    assert len({r["ms"] for r in rows.values()}) == 1
    births = {p: [b for b in r["births"] if b[0] < 230_000] for p, r in rows.items()}
    same = [[b[:2] for b in x] for x in births.values()]
    assert all(x == same[0] for x in same)  # until the others arrive, the same life
    assert rows["few"]["times"][FIRST:] == rows["thin"]["times"][FIRST:] == [0] * (ALL - FIRST)
    assert rows["crowd"]["times"][FIRST:] == rows["add"]["times"][FIRST:]
