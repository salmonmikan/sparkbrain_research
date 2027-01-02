"""chain.py and judge7.py: orders, the sets of the day, what "through" means, and the lines."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import chain
import judge7
import numpy as np
import pytest
from day import MINUTE
from life import _d, _i

FORM = "refill-ear-best-firm"


def test_no_touch_is_one_still_to_be_read_and_back_is_the_other_way_round() -> None:
    on, back = chain.Sets(3, False), chain.Sets(3, True)
    for sets in (on, back):
        for name in "MT":
            sets.pairs(name)
        for name in "PU":
            sets.orders(name)
        touches = [t for name in "RSMTPU" for one in sets.now[name] for t in one]
        assert len(touches) == len(set(touches)) == 4 * 3 * 2 + 2 * chain.ORDERS * 3
    assert on.now["M"] == back.now["M"]
    assert on.now["P"] == [o[::-1] for o in back.now["P"]]


def test_the_next_continuation_is_unlike_the_first_and_the_last() -> None:
    sets = chain.Sets(3, False)
    for _ in range(3):
        last, new = sets.r[-1], sets.other()
        for n, first, was in zip(new, sets.r[0], last, strict=True):
            assert n[0] == first[0]
            assert len(set(n[1]) & set(first[1])) <= 1 and len(set(n[1]) & set(was[1])) <= 1


def test_an_order_taught_runs_through_the_way_it_was_taught() -> None:
    shares = []
    for back in (False, True):
        life = chain.Walker(FORM + chain.STRICT, 42)
        life.run(10_000)
        its = chain.Sets(42, back).orders("O")
        before = chain.goes(life, its, 1)
        chain.walk(life, its, "O", 5 * MINUTE, np.random.default_rng(1))
        shares.append(np.subtract(chain.goes(life, its, 1), before))
    taught, other = np.mean(shares, axis=0)
    assert taught - other > 0.2


def test_the_stricter_spark_waits_for_what_came_in_half_of_the_comings() -> None:
    assert chain.Walker(FORM, 7).birth.poor == 0.2
    assert chain.Walker(FORM + chain.STRICT, 7).birth.poor == 0.5


def test_one_spark_for_a_cue_that_never_comes_the_same_twice() -> None:
    """The ways a cue can lose one of its places would each bear a Spark of their own."""
    cue, rest = chain.Sets(7, False).pairs("M")[0]
    for how in ("less", "other"):
        many, one = (chain.Walker(FORM + chain.STRICT + x, 7, 1.0, how) for x in ("", chain.ONE))
        for life in (many, one):
            life.run(10_000)
            for _ in range(40):
                life.pair((cue, rest), "M")
                life.run(1500)
        assert len(one.sparks) == 1 < len(many.sparks)
        assert {one.receptors.index(u) for u in one.sparks[0].source} == set(cue)
        assert one.sparks[0].enough == 2


def test_just_after_another_spark_a_spark_waits_for_all_its_places() -> None:
    a, b = chain.Sets(7, False).pairs("M")[:2]
    spoke = {}
    for form in ("", chain.WARY):
        life = chain.Walker(FORM + chain.STRICT + chain.ONE + form, 7, 1.0, "less")
        life.run(10_000)
        for _ in range(40):
            for which in (a, b):
                life.pair(which, "M")
                life.run(1500)
        other, its = (next(s for s in life.sparks
                           if set(s.source) == {life.receptors[p] for p in which[0]})
                      for which in (a, b))  # fmt: skip
        for after, much in ((False, 2), (True, 2), (True, 3)):
            n = 0
            for _ in range(20):
                if after:  # the other one speaks, its cue does not come
                    args = (_d([0.0]), _i([other.unit]), _d([chain.CURRENT]))
                    life.lib.sim_inject(life.ptr, 1, *args)
                life.run(12)
                at = life.t
                life.inject([(0.0, p, chain.CURRENT) for p in b[0][:much]])
                life.run(20)
                n += any(t > at for t in its.fired)
                life.run(1500)
            spoke[form, after, much] = n
    assert min(spoke["", False, 2], spoke["", True, 2], spoke["", True, 3]) >= 12, spoke
    assert min(spoke[chain.WARY, False, 2], spoke[chain.WARY, True, 3]) >= 12, spoke
    assert spoke[chain.WARY, True, 2] <= 5, spoke


def test_of_sparks_that_hear_a_part_the_better_one_speaks_and_only_one() -> None:
    """Three cues, each sharing two places with the next. Two places come: the two Sparks that hear
    them both speak, with TURN one. A whole cue comes: with HUSH its neighbours are silent at
    first. (The young field rings on, and its next round can call them up, so only the first.)"""
    said = {}
    for form in ("", chain.HUSH, chain.HUSH + chain.TURN):
        life = chain.Walker(FORM + chain.STRICT + chain.ONE + form, 7, 1.0, "less")
        life.run(10_000)
        half, after = ([int(p) for p in h] for h in chain.World(7).halves)
        cues = [tuple(half[i : i + 3]) for i in range(3)]
        nows = [tuple(after[i : i + 3]) for i in (0, 3, 5)]
        for _ in range(40):
            for which in zip(cues, nows, strict=True):
                life.pair(which, "M")
                life.run(1500)
        its = [next(s for s in life.sparks if set(s.source) == {life.receptors[p] for p in cue})
               for cue in cues]  # fmt: skip
        for name, touch, ms in (("tie", half[1:3], 10), ("whole", half[1:4], 7)):
            n = np.zeros(4, int)
            for _ in range(20):
                at = life.t
                life.inject([(0.0, p, chain.CURRENT) for p in touch])
                life.run(ms)
                spoke = [any(t > at for t in s.fired) for s in its]
                n += [*spoke, spoke[0] and spoke[1]]
                life.run(1500)
            said[form, name] = n.tolist()
    plain, hush, turn = ("", chain.HUSH, chain.HUSH + chain.TURN)
    assert min(said[plain, "tie"][3], said[hush, "tie"][3], *said[plain, "whole"][:3]) >= 15, said
    assert said[turn, "tie"][3] <= 3 and sum(said[turn, "tie"][:2]) >= 15, said
    for form in (hush, turn):
        own = said[form, "whole"]
        assert own[1] >= 15 and max(own[0], own[2]) <= 5, said


def test_a_word_needs_both_kinds_and_the_count_and_the_firing() -> None:
    good = {f"{k}__24": -0.2 if k.startswith("forget") else 1.0 if "grows" in k else 0.2
            for k, _, _ in judge7.LINES.values()}  # fmt: skip
    one = {"of": good, "hz": [[5.0] * 150] * 2, "top_hz": 40.0}
    assert judge7.everything(one, 24)
    for k in ("learn_orders", "hour_orders", "six_orders", "new_ten", "back_ten"):
        assert not judge7.everything(one | {"of": good | {f"{k}__24": -0.1}}, 24)
    assert not judge7.everything(one | {"of": good | {"sparks_grows__24": 1.4}}, 24)
    assert not judge7.everything(one | {"hz": [[5.0] * 150, [5.0] * 100 + [0.5] * 50]}, 24)


def test_the_value_of_an_order_is_the_difference_of_the_two_ways() -> None:
    assert judge7.value("orders", [0.75, 0.25]) == 0.5
    assert judge7.value("pairs", [0.1, 0.4]) == 0.4


class Clock:
    """A field in which nothing happens but time."""

    def __init__(self, *_: Any) -> None:
        self.n, self.t, self.top, self.counts = 128, 0, 0.0, np.zeros(128)
        self.sparks: list[Any] = []
        self.held: dict[int, float] = {}

    def run(self, ms: int) -> None:
        self.t += ms

    def copy(self, *_: Any, **__: Any) -> Clock:
        return Clock()


def test_six_hours_later_the_sets_of_then_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    came: dict[tuple[str, int], Any] = {}
    read: dict[int, list[Any]] = {}

    def teach(life: Clock, its: Any, label: str, ms: int, _: Any) -> None:
        came[label, life.t // chain.HOUR] = its
        life.run(ms)

    def note(what: Callable[[Any], Any]) -> Callable[..., Any]:
        def look(life: Clock, its: Any, *_: Any) -> Any:
            read.setdefault((life.t - 10_001) // chain.HOUR, []).extend(what(its))
            return [[0.0, 0.0]] * 2

        return look

    monkeypatch.setattr(chain, "Walker", Clock)
    monkeypatch.setattr(chain, "come", teach)
    monkeypatch.setattr(chain, "walk", teach)
    monkeypatch.setattr(chain, "ask", note(lambda its: its))
    monkeypatch.setattr(chain, "goes", note(lambda its: [its]))
    monkeypatch.setattr(chain, "field_links", lambda _: (np.ones(1), None))
    monkeypatch.setattr(chain, "alike", lambda *_: {})
    chain.lived(("any", 3, False, 0.0, "more", 16, 0, 1))
    for then in chain.LONG:
        assert read[then + 6][-4:] == [came[k, then] for k in "MTPU"]


def test_only_the_cue_of_an_order_comes_with_a_place_more() -> None:
    order = chain.Sets(5, False).orders("O")[0]
    came: list[list[int]] = []
    for chance in (0.0, 1.0):
        life = chain.Walker(FORM, 5, chance)
        inject = life.inject
        life.inject = lambda its, inject=inject: (came.append([r for _, r, _ in its]), inject(its))  # type: ignore[method-assign]
        life.three(order)
    clean, more = came
    assert clean == [r for touch in order for r in touch]
    assert len(more) == 10 and set(clean[:3]) < set(more[:4]) and more[4:] == clean[3:]


def test_a_wider_field_has_more_places_and_the_old_one_is_as_it_was() -> None:
    old, wide = chain.Walker(FORM, 5), chain.Walker(FORM, 5, width=32)
    few = chain.Walker(FORM, 5, width=32, places=16)
    assert (old.n, wide.n, few.n) == (128, 256, 256)
    assert [len(x.receptors) for x in (old, wide, few)] == [16, 32, 32]
    assert [len(x.half) for x in (old, wide, few)] == [8, 16, 8]
    assert set(few.half) < set(wide.half) | set(chain.World(5, 32).halves[1])
    for life, places in ((wide, 0), (few, 16)):
        halves = chain.World(5, 32, places).halves
        assert list(life.half) == list(halves[0]) and not set(halves[0]) & set(halves[1])
        sets = chain.Sets(5, False, 32, places)
        for order in (sets.orders("O")[0], sets.orders("P")[1]):
            assert set(order[0]) <= set(halves[0]) and set(order[1]) <= set(halves[1])
    assert chain.named("a", 1.0, "less", 32, 16) == "a-w32p16-less"
    assert chain.named("a", 1.0, "less") == "a-less"


def test_twice_as_many_things_come_twice_as_often_and_one_time_is_as_it_was() -> None:
    once, asked, twice = (
        chain.Sets(5, False, 32),
        chain.Sets(5, False, 32, 0, 1),
        chain.Sets(5, False, 32, 0, 2),
    )
    for name in ("N", "M"):
        assert once.pairs(name) == asked.pairs(name)
        assert len(twice.pairs(name)) == 2 * len(once.now[name])
    assert once.orders("O") == asked.orders("O")
    orders = twice.orders("O")
    assert len(orders) == 2 * len(once.now["O"])
    ends = [touch for o in orders for touch in (o[0], o[2])]
    assert len(set(ends)) == len(ends) and all(not set(o[0]) & set(o[2]) for o in orders)
    assert chain.Walker(FORM, 5, width=32).hurry == 1
    assert chain.Walker(FORM, 5, width=32, many=2).hurry == 2
    assert chain.named("a", 1.0, "less", 32, 24, 2) == "a-w32p24x2-less"
    assert chain.named("a", 1.0, "less", 32, 0, 1) == "a-w32-less"


def test_alike_counts_the_sparks_that_listen_to_the_ends_of_an_order() -> None:
    life = chain.Walker(FORM, 5, width=32)
    life.run(10_000)
    order = chain.Sets(5, False, 32).orders("O")[0]
    nobody = {"hear": [[0, 0, 0]] * 2, "step": [[0, 0]] * 4}
    assert chain.alike(life, order) == nobody
    chain.walk(life, [order], "O", 60_000, np.random.default_rng(1))
    its = chain.alike(life, order)
    assert its["hear"][0][2] >= 1 and sum(its["hear"][0]) <= len(life.sparks)
    assert its["step"][0][0] >= 1 and its["step"][1][0] >= 1  # the two steps as taught
    assert its["step"][2] == its["step"][3] == [0, 0]  # nobody was taught the other way
    half = sorted(set(life.half) - set(order[0]))
    near = ((*order[0][:2], half[0]), order[1], (half[1], half[2], half[3]))
    assert chain.alike(life, near)["hear"][0][1] >= 1  # the same Spark, one place off
    each: list[list[float]] = []
    both = chain.goes(life, [order, order[::-1]], 3, each)
    assert len(each) == 2 and both == [round(sum(x) / 2, 4) for x in zip(*each, strict=True)]
    assert both == chain.goes(life, [order, order[::-1]], 3)


@pytest.mark.parametrize("how, n, stay", [("less", 2, 2), ("other", 3, 2)])
def test_a_place_can_stay_away_or_be_another(how: str, n: int, stay: int) -> None:
    sets = chain.Sets(5, False)
    order, pair = sets.orders("O")[0], sets.pairs("N")[0]
    came: list[list[int]] = []
    life = chain.Walker(FORM, 5, 1.0, how).copy(7, learns=True)
    inject = life.inject
    life.inject = lambda its: (came.append([r for _, r, _ in its]), inject(its))  # type: ignore[method-assign]
    life.three(order)
    life.pair(pair)
    for meant, its in zip((order, pair), came, strict=True):
        assert len(set(its[:n])) == n and len(set(its[:n]) & set(meant[0])) == stay
        assert its[n:] == [r for touch in meant[1:] for r in touch]


def test_what_is_there_is_not_run_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    ran: list[Any] = []

    class Here:
        def __init__(self, *_: Any, **__: Any) -> None: ...
        def __enter__(self) -> Here:
            return self

        def __exit__(self, *_: Any) -> None: ...
        def imap_unordered(self, _: Any, todo: list[Any]) -> Any:
            for one in todo:
                arm, wiring, back, chance, *_ = one
                ran.append(one)
                name = chain.named(arm, *one[3:])
                yield {"arm": name, "wiring": wiring, "back": back, "chance": chance, "took_s": 0}

    monkeypatch.setattr(chain, "Pool", Here)
    for chance in ("0", "1", "1"):
        its = f"chain.py --out {tmp_path} --arms any --wirings 3 --chance {chance}"
        monkeypatch.setattr("sys.argv", its.split())
        chain.main()
    assert len(ran) == 4
    monkeypatch.setattr("sys.argv", its.replace("--chance 1", "--chance 0.5").split())
    with pytest.raises(SystemExit, match="chance was 1.0"):
        chain.main()
    names = sorted(p.name for p in (tmp_path / "lives").iterdir())
    assert names == [f"any{m}_{w}_3.json.gz" for m in ("-more", "") for w in ("back", "on")]
    monkeypatch.setattr("sys.argv", [*its.split(), "--width", "32", "--places", "16"])
    chain.main()  # a field of another size is another life
    assert len(ran) == 6 and (tmp_path / "lives" / "any-w32p16-more_on_3.json.gz").exists()
