"""The shared field is the replay family's field; and the lines of experiment 1."""

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import both
import give  # noqa: E402  the replay family's own library, found once keep is there
import pair
import shared
from families import births, keep


@pytest.mark.parametrize("counted", [0.0, 0.1])
def test_without_sparks_it_is_the_replay_familys_field(counted, monkeypatch):
    """Same spikes, same links: an order taught, then 15 s alone."""
    order, relay, alone = keep.order, keep.relay, 15_000
    seed, topology = 1812, 320
    monkeypatch.setattr(keep, "install", give.install)
    theirs, _, _ = keep.teach(seed, "LMR", topology, shared.PHYSICS, alone)
    if counted:
        theirs.lib.sim_apart(theirs.ptr)
        theirs.switch(replace(keep.recall.grown.WIDE, idle_use=counted))
    a = keep.own_spikes(theirs, alone)
    total = order.TRAIN_SETTLE_MS + 20 * order.EVERY_MS + order.REST_MS
    ours = shared.Shared(1_000_000 + seed, total + alone, topology_seed=topology)
    ours.run(order.TRAIN_SETTLE_MS)
    for pokes in relay.cycles("LMR", seed, 20):
        ours.inject(pokes)
        ours.run(order.EVERY_MS)
    ours.run(total - ours.t)
    ours.counted(counted)
    b = ours.run(alone)
    assert len(a[0]) > 100
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
    (old, new), (old_, new_) = keep.learned(theirs, topology, shared.PHYSICS), ours.learned()
    assert old == old_ and len(new) and np.array_equal(new, new_)


def test_silence_only_fades_and_copies_do_not_touch_the_field():
    g = shared.Shared(1812, 4000, topology_seed=320)
    g.run(3000)
    before = g.learned()
    g.frozen(1, 500).run(500)
    assert g.t == 3000 and g.learned()[0] == before[0]
    g.wither(20_000)
    after = g.learned()[0]
    assert g.t == 3000 and all(0 < after[k] <= before[0][k] for k in after)
    assert sum(after.values()) < sum(before[0].values())


def test_what_was_counted_towards_new_links_fades_in_silence_too():
    """As much as in the running field, where nothing fires either once it is quiet."""
    g = shared.Shared(1812, 4000, topology_seed=320)
    g.run(3000)
    was = g.counts()
    g.wither(20_000)
    assert np.abs(was).max() > 0.5
    assert np.allclose(g.counts(), was * np.exp(-20_000 / shared.RULE.tau_ms))


def test_a_born_units_links_fade_as_in_rule_reversal():
    """Four times slower than the field's own, and slower still with every hit."""
    life = shared.in_shared(pair.hush.Hush, 1812, pair.SPARKS, 9000, 320)
    cue, rest = pair.turn.stimuli(1812)[0]
    life.run(3000)
    for _ in range(4):
        life.touch(cue, "cue")
        life.run(pair.turn.GAP - 2)
        life.touch(rest, "rest")
        life.run(1000)
    was = life.g.more()
    life.g.wither(20_000)
    born = (was["src"] >= life.g.n) & (was["w"] > 0)
    assert born.sum() >= 3 and was["use"][born].max() > 1
    tau = shared.RULE.tau_ms / pair.turn.RULE.forget * (1 + was["use"][born])
    assert np.allclose(life.g.more()["w"][born], was["w"][born] * np.exp(-20_000 / tau))


def test_births_family_is_put_back():
    was = shared.life.Growing, pair.turn.RULE
    shared.in_shared(lambda: None)
    assert (shared.life.Growing, pair.turn.RULE) == was


def lives(order_after, new_after):
    """A wiring whose lives gave these numbers, whichever way was taught; the left way always
    runs 0.1 more often, as when a rule lesson favours it."""
    out = []
    for way in both.WAYS:
        for name in both.ARMS:
            looks = {}
            for at in ("taught", "alone", "new16", "new32"):
                if at in both.SKIP.get(name, ()):
                    continue
                m = order_after[name] if at != "taught" else 0.5
                on = [m + 0.1, 0.0] if way == "LMR" else [0.1, m]
                first = new_after[name] if at.startswith("new") else 0.05
                looks[at] = {"runs_on": on, "new_first": first, "t_ms": 1}
            out.append({"seed": 1, "way": way, "arm": name, "looks": looks})
    return out


def judged(order_after, new_after):
    rows = []
    for k in range(8):
        wobble = (k - 3.5) / 1000
        x = {n: v + wobble * (i + 1) for i, (n, v) in enumerate(order_after.items())}
        r = {n: v + wobble * (i + 1) for i, (n, v) in enumerate(new_after.items())}
        rows.append({"topology": k, "usable": True, "lives": []} | both.summarise(lives(x, r)))
    return both.over_wirings(rows)


def test_a_way_that_is_favoured_anyway_falls_out():
    got = both.summarise(lives(dict.fromkeys(both.ARMS, 0.4), dict.fromkeys(both.ARMS, 1.0)))
    assert got["order_alone_both"] == pytest.approx(0.4)
    assert got["kept"] == got["cost"] == 0


def test_the_lines():
    order = {"both": 0.45, "silent": 0.2, "no_sparks": 0.4, "same_rule": 0.5, "neither": 0.2}
    rule = {"both": 0.95, "silent": 0.95, "no_sparks": 0.5, "same_rule": 0.5, "neither": 0.5}
    good = judged(order, rule)["verdict"]
    assert good["both"] and good["costs"] and not good["half_lost"]
    wiped = judged(order | {"both": 0.1}, rule)["verdict"]
    assert wiped["half_lost"] and wiped["sparks_cost"] and not wiped["still_there"]
    assert not wiped["both"] and wiped["relearned"]
    stuck = judged(order, rule | {"both": 0.6})["verdict"]
    assert stuck["relearned"] and not stuck["not_hindered"] and not stuck["both"]
    lost = judged(order | {"silent": 0.45}, rule)["verdict"]
    assert not lost["kept"] and not lost["both"]


def test_it_stops_at_the_wiring_that_makes_it_enough():
    rows = {t: {"usable": t % 2 == 0} for t in (10, 11, 12, 14)}
    assert both.enough(rows, 10, 2) == 12
    assert both.enough(rows, 10, 3) is None
    assert len(both.cut(rows, 10, 2)) == 3


def test_every_wiring_has_its_own_lives():
    assert len({s for t in range(100) for s in both.seeds(11201 + t)}) == 100 * both.LIVES


def test_noise_is_the_same_when_kept(monkeypatch):
    draw = births.kicks
    monkeypatch.setattr(births, "kicks", draw)
    a = draw(5, 128, 0.001, 200_000)
    both.keep_noise()
    b = births.kicks(5, 128, 0.001, 200_000)
    assert births.kicks(5, 128, 0.001, 200_000) is b
    assert all(np.array_equal(x, y) for x, y in zip(a, b, strict=True))
