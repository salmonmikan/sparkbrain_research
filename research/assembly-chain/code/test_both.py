"""both.py: the field with no order in it, the four lines of part 1, the count over wirings."""

import amount
import both
import grow
import grown
import numpy as np
import order
import relay

TOP, PHYSICS = 320, order.FieldPhysics(inhibition=2.0)
REF = order.Field(PHYSICS, 0, 1, TOP)


def _taught():
    lives = []
    grow.install()

    def prepare(live):
        grow.use(live, REF.src, REF.dst, REF.w, grow.Growth(), 3)
        lives.append(live)

    cycles = relay.cycles("LMR", 3, both.CYCLES)
    old = order.train(3, TOP, cycles, PHYSICS, grown.WIDE, prepare)
    return old, grow.born(lives[0])


def _between(new, a, b):
    s, t = (new[:, i].astype(int) % grow.WIDTH for i in (0, 1))
    return new[np.isin(s, order.PLACES[a]) & np.isin(t, order.PLACES[b]), 2].sum()


def test_evened_out_field_runs_neither_way():
    learned, new = _taught()
    old, both_ways = both.even_out(learned, new, REF)
    assert _between(new, "L", "M") > 2 * _between(new, "M", "L")
    senders = set(REF.src[REF.w > 0].tolist())
    got = {(int(s), int(t)): w for s, t, w, _ in both_ways}
    assert not set(got) & set(old)  # respond() would give them the old weight
    assert {s for s, _ in got} <= senders
    free = [(s, t) for s, t in got if t in senders and (t, s) not in old]
    assert len(free) > 500 and all((t, s) in got for s, t in free)
    assert np.allclose([got[p] for p in free], [got[p[::-1]] for p in free])


def test_evened_out_field_is_as_strong_and_keeps_the_wiring_it_started_with():
    learned, new = _taught()
    old, both_ways = both.even_out(learned, new, REF)
    total = sum(learned.values()) + new[:, 2].sum()
    assert np.isclose(sum(old.values()) + both_ways[:, 2].sum(), total)
    bare, none = both.even_out(learned, new[:0], REF)
    ends = zip(REF.src.tolist(), REF.dst.tolist(), strict=True)
    first = {e: w for e, w in zip(ends, REF.w, strict=True) if w > 0}
    assert len(none) == 0 and bare.keys() == first.keys() == learned.keys()
    assert np.ptp([bare[e] / first[e] for e in first]) < 1e-9


def _raw(events, lives=4):
    """One condition; events: (life, poke, cut, branch, ms, Assembly)."""
    ev = np.array([(0, *e) for e in events], np.uint16)
    return {"events": ev, "owner": np.array([0, 1, 2, 3, 4, -1]), "seeds": np.arange(lives)}


def _made(follow):
    """Poked, 0 comes on at once and later either 1 then 2 or 3 then 4; or two at random times."""
    rng, rows = np.random.default_rng(0), []
    for life in range(4):
        for b in range(order.BRANCHES):
            rows += [(life, order.POKES.index("L"), cut, b, 3, 0) for cut in (0, 1)]
            first, second = 30 + rng.integers(100, size=2)
            pair = (1, 2) if b % 2 else (3, 4)
            if follow:
                second = first + 5
            else:
                pair = rng.choice([1, 2, 3, 4], 2, replace=False)
            ms = zip((first, second), pair, strict=True)
            rows += [(life, order.POKES.index("L"), 0, b, t, a) for t, a in ms]
    return rows


def test_a_chain_meets_the_lines_and_unrelated_onsets_do_not():
    chain = both.after(both.Trials(_raw(_made(True)), 0), "L")
    loose = both.after(both.Trials(_raw(_made(False)), 0), "L")
    assert chain["lines"] == [True, True, True] and chain["order"][0] == 1
    assert loose["lines"] == [True, False, False]
    assert chain["beyond"][0] == 2 and chain["beyond_cut"][0] == 0  # the poked one is left out


def test_a_road_that_never_varies_is_called_unordered():
    """What experiment 17 ran into: swapping names among trials keeps an order they all share."""
    rng, rows = np.random.default_rng(0), []
    for life in range(4):
        for b in range(order.BRANCHES):
            rows += [(life, order.POKES.index("L"), cut, b, 3, 0) for cut in (0, 1)]
            for i, a in enumerate((1, 2, 3)):
                rows.append((life, order.POKES.index("L"), 0, b, 30 + 12 * i + rng.integers(6), a))
    got = both.after(both.Trials(_raw(rows), 0), "L")
    assert got["order"] == [1, 1, 1] and got["order_null"] == 1
    assert not got["lines"][2]


def test_with_half_only_an_order_that_goes_either_way_fails():
    """Experiment 18: names swapped or not no longer matters, pairs in no set order still fail."""
    got = {k: both.after(both.Trials(_raw(_made(k)), 0), "L", half=True) for k in (True, False)}
    assert got[True]["lines"] == [True, True, True]
    assert got[False]["lines"] == [True, False, False]


def test_uncut_runs_are_what_amount_reads():
    raw = _raw([(0, 1, 0, 2, 30, 1), (0, 1, 1, 2, 31, 2)])
    assert both.whole(raw)["events"].tolist() == [[0, 0, 1, 2, 30, 1]]


def _row(grow_, even_):
    row = {}
    part = {"beyond": [1, 1, 1], "chain": [1, 1, 1], "order": [1, 1, 1], "tells": [1, 1, 1]}
    part |= {"chain_null": 0.0, "order_null": 0.5}
    for kind, (first, second) in {"one": (1, 0), "grow": grow_, "even": even_}.items():
        met = {"met": dict.fromkeys(both.LINES, bool(first))}
        row |= {f"part1_{kind}_{a}": part | met for a in amount.TEACH}
        for k in ("taught", "reverse", "shuffled", "over_reverse", "over_shuffled"):
            row[f"{k}_{kind}"] = [0.1, 0, 0]
        row |= {f"null_{kind}": 0.0, f"new_{kind}": 0.0, f"runaway_{kind}": 0}
        row |= {f"first_{kind}": bool(first), f"second_{kind}": bool(second)}
        row[f"both_{kind}"] = bool(first and second)
    return row | {"part1_before": part | {"met": dict.fromkeys(both.LINES, True)}}


def test_lines():
    rows = [_row((1, i < 24), (1, i < 4)) for i in range(32)]
    got = both.over_wirings(rows)
    assert got["both_grow"] == 24 and got["both_even"] == 4 and got["only_grow"] == 20
    assert all(got["verdict"].values())
    rows[0] = _row((1, 0), (1, 1))
    assert not both.over_wirings(rows)["verdict"]["same_field"]
    rows[30] = _row((1, 1), (1, 1))
    assert not both.over_wirings(rows)["verdict"]["wave_fails"]


def test_the_old_count_is_kept_beside_the_new_one():
    rows = [_row((1, 1), (0, 0)) | {"half": True} for _ in range(4)]
    for arm in both.STARTS:
        part = rows[0][f"part1_grow_{arm}"]
        rows[0][f"part1_grow_{arm}"] = part | {"order_null": 1.0}
    got = both.over_wirings(rows)
    assert got["both_grow"] == 4 and got["both_swap_grow"] == 3 and got["both_swap_even"] == 0
    assert "both_swap_grow" not in both.over_wirings([_row((1, 1), (0, 0))] * 2)
