"""The shared field is the replay family's field; and the lines of experiment 1."""

import copy
import subprocess
import sys
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import both
import days
import gate
import give  # noqa: E402  the replay family's own library, found once keep is there
import hour
import listen
import meek
import noise
import pair
import regate
import shared
import swap
import used
import whole
import wobble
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
        got = both.summarise(lives(x, r), both.EXP1)
        rows.append({"topology": k, "usable": True, "lives": []} | got)
    return both.over_wirings(rows, both.EXP1)


def test_a_way_that_is_favoured_anyway_falls_out():
    flat = lives(dict.fromkeys(both.ARMS, 0.4), dict.fromkeys(both.ARMS, 1.0))
    got = both.summarise(flat, both.EXP1)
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


def hour_wiring(order, first, k):
    """A wiring of experiment 2: order[arm][moment] and first[arm][moment]."""
    out = []
    for way in both.WAYS:
        for name in hour.ARMS:
            looks = {}
            for at in ("taught", "alone", "new32", "again"):
                if at in hour.SKIP.get(name, ()):
                    continue
                m = order[name].get(at, 0.5) + (k - 3.5) / 1000
                on = [m, 0.0] if way == "LMR" else [0.0, m]
                new = first[name].get(at, 0.05) + (k - 3.5) / 1000
                looks[at] = {"runs_on": on, "new_first": new, "t_ms": 1}
            out.append({"seed": 1, "way": way, "arm": name, "looks": looks})
    return {"topology": k, "usable": True, "lives": out} | both.summarise(out, hour.EXP2)


def test_the_lines_of_the_hour():
    order = {n: {"alone": 0.5, "new32": 0.5, "again": 0.4} for n in hour.ARMS}
    order["silent"] = {"alone": 0.0, "new32": 0.4, "again": 0.0}
    first = {n: {"alone": 0.1, "new32": 0.95, "again": 0.9} for n in hour.ARMS}
    first["silent"] = {"alone": 0.5, "new32": 0.9, "again": 0.5}
    first["fading"]["again"] = 0.3
    first["as_is"]["alone"] = 0.4

    def judged(o, f):
        rows = [hour_wiring(o, f, k) for k in range(8)]
        return both.over_wirings(rows, hour.EXP2)["verdict"]

    good = judged(order, first)
    assert good["all"] and good["old_rule_returns"] and good["needs_cells"]
    back = judged(order, first | {"kept": {"alone": 0.1, "new32": 0.95, "again": 0.3}})
    assert back["relearned"] and not back["rule_2h"] and not back["all"]
    gone = judged(order, first | {"kept": {"alone": 0.5, "new32": 0.95, "again": 0.9}})
    assert not gone["rule_1h"] and gone["rule_2h"] and not gone["all"]
    lost = judged(order | {"kept": {"alone": 0.5, "new32": 0.5, "again": 0.0}}, first)
    assert lost["order_1h"] and not lost["order_2h"] and not lost["all"]


def test_the_arms_differ_only_as_the_plan_says():
    """As cells: the field's noise and homeostasis, links kept by firing together, no mark that
    wears off. As in experiment 1: rule-reversal's own Sparks."""
    assert pair.sparks(hour.ARMS["as_is"]) is pair.SPARKS
    kept, fading = pair.sparks(hour.ARMS["kept"]), pair.sparks(hour.ARMS["fading"])
    assert kept.birth.homeo and kept.birth.keep == "fire" and kept.ease_s > 1e6
    assert replace(kept, ease_s=fading.ease_s) == fading and fading.ease_s == pair.SPARKS.ease_s
    assert pair.sparks(hour.ARMS["silent"]) == kept


def test_a_second_time_alone_is_read():
    plan = pair.Plan(cycles=1, old=1, alone_s=1, new=(1,), again_s=1, tries=1)
    found = both.usable(11204)
    looks = pair.live(23002, 11204, hour.ARMS["kept"], "LMR", plan, *found, skip=("taught",))
    assert list(looks) == ["alone", "new1", "again"]
    assert looks["again"]["t_ms"] >= looks["new1"]["t_ms"] + 1000


# ---- experiment 3: a field that has been in use


usable = lru_cache(both.usable)


def used_life(form, topology=11204, hours=0.1):
    found = usable(topology)
    u = used.Used(23002, topology, form, *found)
    return u, used.born(u.seed, topology, form, hours)


def test_a_twin_lives_on_as_the_field_would():
    u, life = used_life(gate.ARMS["mended"])
    u.rounds(life, 0, False, 3, 0, 0)
    x = used.twin(life)
    for y in (life, x):
        u.rounds(y, 0, False, 2, 0, 1)
    assert x.g.t == life.g.t and list(x.at) == list(life.at) and x.rate == life.rate
    assert all(np.array_equal(a, b) for a, b in zip(x.g.learned(), life.g.learned(), strict=True))


def test_reading_leaves_the_field_alone():
    u, life = used_life(gate.ARMS["kept"])
    u.teach(life, "LMR", 1)
    t, links, there = life.g.t, life.g.learned(), list(life.at)
    seen = u.look(life, 1)
    assert life.g.t == t and list(life.at) == there and seen["sparks"] == len(there)
    assert all(np.array_equal(a, b) for a, b in zip(life.g.learned(), links, strict=True))
    assert not used.bare(life).at


def test_everyday_life_keeps_time():
    u, life = used_life(gate.ARMS["kept"], hours=0.2)
    u.everyday(life, 1)
    assert life.g.t == used.BLOCK_MS


def test_a_faded_grown_link_gives_its_place_back():
    for back in (False, True):
        u, life = used_life(used.Form(gate.ARMS["kept"].arm, True, 10, back, "called"))
        u.order(life, "LMR")
        before = len(life.g.learned()[1])
        life.g.wither(6 * used.HOUR)
        life.run(200)
        after = len(life.g.learned()[1])
        assert before > 50 and (after < before / 2 if back else after >= before), (before, after)


def test_protection_that_fades_does_so_in_silence_too():
    """An hour at once leaves what the running field's steps of 50 ms leave."""
    u, life = used_life(gate.ARMS["mended"])
    u.order(life, "LMR")
    at_once, by_steps = used.twin(life), used.twin(life)
    at_once.g.wither(20_000)
    for _ in range(400):
        by_steps.g.wither(50)
    was, a, b = life.g.more(), at_once.g.more(), by_steps.g.more()
    for k in ("w", "use"):
        assert np.allclose(a[k], b[k], rtol=1e-9, atol=0) and not np.allclose(a[k], was[k])


def test_no_link_appears_where_none_may():
    grown = {}
    for grows in (True, False):
        u, life = used_life(used.Form(gate.ARMS["kept"].arm, grows=grows))
        u.order(life, "LMR")
        grown[grows] = len(life.g.learned()[1])
    assert grown[True] > 50 and grown[False] == 0


def test_calm_born_units_only_answer_while_something_came_in_lately():
    alone = {}
    for calm_s in (0, 10):
        u, life = used_life(replace(gate.ARMS["kept"], calm_s=calm_s))
        u.rounds(life, 0, False, 8, 0, 0)
        assert life.at
        t, was = life.g.t, life.g.state()["base"][list(life.at)].copy()
        for ms in (7000, 60_000):  # the first of the two ends within ten seconds of the last input
            life.run(ms)
            alone[calm_s, ms] = sum(x > t for s in life.at.values() for x in s.fired)
            moved = not np.array_equal(life.g.state()["base"][list(life.at)], was)
            assert moved == (not calm_s or ms == 60_000)
    assert alone[10, 7000] <= alone[0, 7000] / 4 and alone[10, 60_000] > alone[10, 7000]


def test_a_meek_born_unit_quiets_only_while_it_answers():
    """Ten seconds after the last input its quieting links carry nothing; until then they do."""
    u, life = used_life(regate.READY)
    u.rounds(life, 0, False, 8, 0, 0)
    assert any(life.quiets.values())
    for late, same in ((0, True), (20_000, False)):
        rate = []
        for on in (False, True):
            twin = used.twin(life)
            twin.run(late)
            twin.g.meek(on)
            twin.run(5000)
            rate.append(twin.rate[-50:])
        assert (rate[0] == rate[1]) == same


def test_a_born_unit_can_keep_its_ears():
    """With ``whole`` only what a born unit hears by stays; all else fades as before."""
    u, life = used_life(gate.ARMS["kept"])
    u.rounds(life, 0, False, 8, 0, 0)
    was, left = life.g.state(), {}
    ears = np.isin(was["dst"], list(life.at)) & (was["w"] > 0)
    mouths = np.isin(was["src"], list(life.at)) & (was["w"] > 0)
    assert ears.any() and mouths.any()
    for kept in (False, True):
        twin = used.twin(life)
        twin.g.whole(kept)
        twin.g.wither(600_000)
        now = twin.g.state()
        left[kept] = [now["w"][x] / was["w"][x] for x in (ears, mouths)]
    assert np.all(left[True][0] == 1) and np.all(left[False][0] < 0.9)
    assert np.array_equal(left[True][1], left[False][1])


def test_a_place_that_fired_just_before_its_touch_was_felt():
    """It can't fire again, so without ``early`` nothing is born that goes on from it."""
    felt = {}
    for early in (0, 12):
        u, life = used_life(replace(gate.ARMS["kept"], early=early))
        life.run(300)
        units = life.row[list(used.order.PLACES["M"])].tolist()
        life.g.inject([(0, r, used.turn.CURRENT) for r in used.order.PLACES["M"]])
        life.run(1)
        life.touch(tuple(used.order.PLACES["M"]), "order")
        felt[early] = {x for t, x in life.felt if x in units}
        assert all(life.g.t - 3 <= t <= life.g.t for t, _ in life.felt)
    assert not felt[0] and felt[12] == set(units)


def test_an_order_that_comes_as_touches_is_read_in_the_field_itself():
    found = usable(11204)
    u = used.Used(23002, 11204, regate.READY, *found, touched=True)
    lead = {}
    for way in used.WAYS:
        life = used.born(u.seed, 11204, regate.READY, 0.1)
        life.run(used.order.TRAIN_SETTLE_MS)
        u.order(life, way)
        t, there = life.g.t, list(life.at)
        assert there and [x["label"] for x in life.touches] == ["order"] * 3 * used.CYCLES
        seen = u.look(life, 1)
        assert life.g.t == t and list(life.at) == there
        assert all(a >= b for a, b in zip(seen["middle"], seen["runs_on"], strict=True))
        assert seen["links"] == u.runs(life)
        lead[way] = seen["runs_on"][0] - seen["runs_on"][1]
    assert lead["LMR"] > 0.3 and lead["RML"] < -0.3


def test_the_forms_of_the_mend_differ_only_as_the_plan_says():
    ready, arms = regate.READY, regate.ARMS
    assert replace(ready, early=0) == arms["unfelt"]
    assert replace(ready, early=0, whole=False, calm_s=0, pace=0) == gate.ARMS["mended"]
    assert list(arms) == ["ready", "kept", "unfelt"] and arms["kept"] == gate.ARMS["kept"]
    assert regate.MEND.touched and not gate.GATE.touched and regate.MEND.first > 11801


def gate_wiring(k, **values):
    """A wiring whose lines all hold, but for ``values``, which are for every form."""
    row = {"topology": k, "usable": True, "lives": {}}
    for a in gate.ARMS:
        v = {x: 0.2 for w in gate.READ.values() for x in sum(w.values(), ())}
        v |= {x: -0.2 for x in gate.MUST_FAIL.values()}
        v |= {f"{x}_{t}": 0.3 for x in ("order", "cont") for t in ("young", "taught_1", "taught_2")}
        v |= {"order_hour_1": 0.2, "cont_hour_1": 0.2}
        for h in gate.HOURS:
            v |= {f"hz_low_{h}": 2.0, f"hz_high_{h}": 5.0, f"fullest_{h}": 40.0}
        row |= {f"{x}_{a}": y + k / 1000 for x, y in (v | values).items()}
    return row


def test_the_words_of_the_gate():
    def said(**values):
        rows = [gate_wiring(k, **values) for k in range(8)]
        return gate.over_wirings(rows)["verdict"]["kept_2"]

    assert said()["answer"] == "yes" and said()["wirings_with_all"] == 1
    assert said(learn_order_2=-0.1)["answer"] == "no"
    assert said(learn_order_2=-0.0035)["answer"] == "undecided"
    assert said(fullest_2=120.0)["answer"] == "undecided"
    for bad in ({"unused_cont_2": 0.1}, {"untaught_order_2": 0.0, "learn_order_2": -0.1}):
        assert said(**bad)["answer"] == "undecided" and "no use" in said(**bad)["lines"].values()
    assert said(learn_order_1=-0.1)["answer"] == "yes"  # read at one hour, not at two


def test_the_values_of_the_gate():
    def look(lead, own, bare=0.0):
        return {"runs_on": [max(lead, 0), max(-lead, 0)], "old": own, "new": 0.1,
                "bare_old": bare, "bare_new": 0.0}  # fmt: skip

    seen = {}
    for sign, way in ((1, "LMR"), (-1, "RML")):
        seen[f"young_{way}"] = look(0.4 * sign, 0.6, 0.2)
        seen[f"taught_1_{way}"] = look(0.3 * sign, 0.3)
        seen[f"taught_2_{way}"] = look(0.1 * sign, 0.2, 0.1)
        seen[f"silent_1_{way}"] = look(0.0, 0.0)
        seen[f"hour_1_{way}"] = look(0.2 * sign, 0.25)
        seen[f"alone_1_{way}"] = look(0.25 * sign, 0.1)
        seen |= {f"before_taught_{h}_{way}": look(0.9, 0.3, 0.2) for h in gate.HOURS}
    for h in gate.HOURS:
        seen |= {f"everyday_{h}": look(0, 0.5), f"changed_{h}": look(0, -0.1)}
        seen |= {f"back_{h}": look(0, 0.4), f"field_{h}": {"hz_low": 1.0}}
    v = gate.summarise({"kept": seen})
    want = {"learn_order_1": 0.1, "learn_order_2": -0.1, "learn_cont_1": 0.1, "learn_cont_2": -0.1,
            "memory_order_2": 0.05, "memory_cont_2": 0.1, "unused_cont_2": -0.15, "adapt_1": 0.2,
            "adapt_back_2": 0.3, "unchanged_1": -0.4, "hz_low_2": 1.0, "order_alone_1": 0.25,
            "untaught_order_1": -0.2, "untaught_cont_2": -0.1}  # fmt: skip
    assert {k: v[f"{k}_kept"] for k in want} == pytest.approx(want)


# ---- experiment 5: six hours, and new things every hour


class Heard:
    """Stands in for a life: only keeps what touched it, and when."""

    def __init__(self, t):
        self.g, self.came = SimpleNamespace(t=t), []

    def run(self, ms):
        self.g.t += ms

    def touch(self, places, label):
        self.came.append((self.g.t, places))
        self.g.t += 2


def test_every_hour_has_cues_of_its_own():
    u = days.Days(23002, 11204, regate.READY, None, None, True)
    whose = {}
    for at in (0, 1, 5):
        life = Heard(at * used.HOUR)
        u.everyday(life, 6)
        assert life.g.t == (at + 1) * used.HOUR
        for t, places in life.came:
            minute = t % used.BLOCK_MS / 60_000
            assert minute < 4
            of = [k for k, s in enumerate(u.sets) if places in [x for p in s[:3] for x in p]]
            whose.setdefault((at, minute < 2), []).append(set(of))
    for (at, early), sets in whose.items():
        assert set.intersection(*sets) == {0 if early else 3 + at}
        assert len(sets) > 200
    changed = Heard(0)
    u.everyday(changed, 1, new=True)
    rests = {p for t, p in changed.came if t < 120_000}
    assert {tuple(x) for _, x in u.sets[0][3:]} <= rests and u.sets[0][0][1] not in rests


def test_what_is_read_at_six_hours():
    exp = days.SIX
    assert exp.hours == (1, 2, 6) and exp.taught == [1, 2, 5, 6] and gate.GATE.taught == [1, 2]
    lines = gate.lines_at(exp.hours)
    assert "memory" not in lines[1] and lines[6]["memory"] == ("memory_order_6", "memory_cont_6")
    assert gate.must_fail(exp.hours)["memory_cont_6"] == "unused_cont_6"
    look = {"runs_on": [0.4, 0.0], "old": 0.5, "new": 0.0, "bare_old": 0.0, "bare_new": 0.0}
    seen = {f"{at}_{w}": dict(look) for w in used.WAYS for at in
            ("young", *(f"{x}_{h}" for x in ("taught", "before_taught") for h in exp.taught),
             *(f"{x}_{h}" for x in ("silent", "hour") for h in (1, 5)))}  # fmt: skip
    for h in exp.hours:
        seen |= {f"{at}_{h}": dict(look) for at in ("everyday", "changed", "back")}
    seen |= {f"field_{h}": {"sparks": h} for h in exp.taught}
    for w in used.WAYS:
        seen[f"taught_5_{w}"]["old"], seen[f"hour_5_{w}"]["old"] = 0.6, 0.4
    v = gate.summarise({"ready": seen}, exp)
    assert v["memory_cont_6_ready"] == pytest.approx(0.1) and "memory_cont_1_ready" not in v
    assert v["sparks_6_ready"] == 6 and "adapt_5_ready" not in v and "learn_cont_5_ready" in v


def test_the_forms_of_six_hours():
    a = days.ARMS
    assert a["ready"] == a["same"] == regate.READY and dict(days.SIX.days).keys() == {
        "ready",
        "off",
    }
    assert not a["off"].grows and a["off"].arm.counted == 0
    assert replace(a["off"], grows=True, arm=regate.READY.arm) == regate.READY


def test_meek_differs_from_ready_in_one_thing_only():
    exp = meek.MEEK
    assert exp.arms["ready"] == regate.READY and not regate.READY.meek
    assert replace(exp.arms["meek"], meek=False) == regate.READY != exp.arms["meek"]
    assert (exp.hours, exp.touched) == (days.SIX.hours, days.SIX.touched)
    assert dict(exp.days) == dict.fromkeys(exp.arms, days.Days)
    assert exp.first > days.SIX.first + 112  # no wiring of experiment 5


# ---- experiment 7: a whole day


def test_the_long_noise_is_kicks_at_the_same_rate(monkeypatch):
    monkeypatch.setattr(noise, "LONG_MS", 0)
    first, unit, time = noise.kicks(5, 128, 0.002, 1_500_000)
    wide = 128 + births.SPARE
    assert len(first) == 1_500_001 and first[0] == 0 and first[-1] == len(unit) == len(time)
    assert len(unit) / (wide * 1500) == pytest.approx(2, rel=0.01)
    each = np.bincount(unit, minlength=wide)
    assert len(each) == wide and each.min() > 2700 and each.max() < 3300  # 3000, give or take 55
    ms = np.repeat(np.arange(1_500_000), np.diff(first))
    assert np.array_equal(np.floor(time).astype(int), ms)
    twice = unit[1:][np.diff(ms) == 0] <= unit[:-1][np.diff(ms) == 0]
    assert not twice.any()  # nobody is kicked twice in one ms
    again = noise.kicks(5, 128, 0.002, 1_500_000)
    assert all(np.array_equal(a, b) for a, b in zip((first, unit, time), again, strict=True))


def test_short_noise_is_as_ever():
    for a, b in zip(
        noise.kicks(5, 128, 0.002, 3000), births.kicks(5, 128, 0.002, 3000), strict=True
    ):
        assert np.array_equal(a, b)


def waits(life, hours):
    """A copy after so long without anything, born units that went taken away."""
    x = used.twin(life)
    x.g.reopen(True, 0, True)  # the record of use doesn't fade: one step instead of thousands
    x.g.wither(int(hours * used.HOUR))
    x.reap()
    return x


def test_what_was_right_often_lives_longer_and_as_loud():
    """Nothing comes. How long a born unit lives goes by how often it was right, and until it
    goes it says what it said, though its links are weaker."""
    for form, lasts in ((whole.LASTING, True), (whole.BESIDE["brief"][0], False)):
        u, life = used_life(form)
        u.rounds(life, 1, False, 1, 0, 0)
        once = set(life.at)
        u.rounds(life, 2, False, 16, 0, 0)
        often = set(life.at) - once
        later = {hours: waits(life, hours) for hours in (0.25, 3, 7, 9)}
        left = {h: (len(once & set(x.at)), len(often & set(x.at))) for h, x in later.items()}
        assert once and often and left[9] == (0, 0)
        if not lasts:
            assert left[3] == (0, 0)
            continue
        assert left[0.25][0] and not left[3][0] and left[7][1]
        now, then = life.g.more(), later[3].g.more()
        out = np.isin(then["src"], list(later[3].at)) & (then["w0"] > 0) & (then["w"] > 0)
        assert np.all(then["w"][out] < 0.6 * now["w0"][out])
        assert u.brings(later[3], 2)["old"] > 0.7 * u.brings(life, 2)["old"] > 0.2


def test_trimming_changes_nothing_that_is_to_come():
    u, life = used_life(whole.LASTING)
    u.rounds(life, 0, False, 6, 0, 0)
    x = used.twin(life)
    used.trim(x)
    assert not x.touches and life.touches
    for y in (life, x):
        u.rounds(y, 1, False, 4, 0, 1)
    assert list(x.at) == list(life.at) and x.rate == life.rate
    assert np.array_equal(x.g.state()["w"], life.g.state()["w"])


def test_nothing_comes_from_twelve_to_eighteen():
    u = whole.Whole(23002, 11204, whole.LASTING, None, None, True)
    life = Heard(whole.SETTLE + 11 * used.HOUR)
    u.lives(life, 8 * 6)
    hours = {(t - whole.SETTLE) // used.HOUR for t, _ in life.came}
    assert hours == {11, 18} and life.g.t == whole.SETTLE + 19 * used.HOUR
    assert u.sets[3 + 23] == days.Days(23002, 11204, whole.LASTING, None, None, True).sets[3 + 23]
    assert len(u.sets) == 3 + whole.DAY + 2


def test_once_is_a_tenth_of_an_order_and_ten_seconds():
    u, life = whole.Whole(23002, 11204, whole.LASTING, None, None, True), Heard(0)
    u.once(life, "LMR", 1)
    places = [p for _, p in life.came]
    want = [tuple(used.order.PLACES[k]) for k in "LMRLMR"]
    assert places[:6] == want and life.g.t == life.came[6][0] + whole.SHORT_MS


def test_the_forms_of_the_day():
    w, lasting = whole.BESIDE, whole.LASTING
    assert w["meek"][0] == meek.ARMS["meek"] and lasting.meek and lasting.lives_h == 8
    assert replace(lasting, lives_h=0, arm=replace(lasting.arm, fire=True)) == w["meek"][0]
    assert replace(w["brief"][0], lives_h=8) == lasting == replace(w["stays"][0], lives_h=8)
    off = w["off"][0]
    assert not off.grows and off.arm.counted == 0
    assert replace(off, grows=True, arm=lasting.arm) == lasting
    assert whole.FIRST > meek.MEEK.first + 92  # no wiring of experiment 6


def day_seen(look):
    """A life in which everything holds."""
    good = {"old": 0.6, "new": 0.0, "bare_old": 0.0, "bare_new": 0.0}
    seen = {"count": [[20, 10]] * 24}
    short = {"runs_on": [0.1, 0.1], **good, "old": 0.1}
    at = ["young", *(f"taught_{h}" for h in {*look.hours, *look.hour, *look.six})]
    at += [*(f"hour_{h}" for h in look.hour), *(f"six_{h}" for h in look.six)]
    for i, way in enumerate(used.WAYS):
        on = {"runs_on": [0.8, 0.0][:: 1 - 2 * i], **good}
        seen |= {f"{x}_{way}": on for x in at}
        seen |= {f"before_{x}_{way}": short for x in at if x[0] in "yt"}
        if look.once:
            seen |= {f"{x}_{h}_{way}": short for h in look.six for x in ("once", "oncesix")}
    for h in (1, 2, 6, 12, 18, 24):
        seen |= {f"field_{h}": {"hz_low": 2.0, "hz_high": 5.0, "fullest": 40.0}}
        seen |= {f"everyday_{h}": good, f"back_{h}": good, f"changed_{h}": {**good, "old": -0.5}}
    return seen


def test_the_values_of_the_day():
    look = whole.Look()
    seen = day_seen(look)
    seen["count"] = [[1, 1]] * 6 + [[20, 10]] * 6 + [[99, 99]] * 6 + [[21, 13]] * 6
    seen["oncesix_12_LMR"] = {**seen["oncesix_12_LMR"], "runs_on": [0.4, 0.0], "old": 0.5}
    v = whole.values(seen, look)
    want = {"learn_order_24": 0.4, "learn_cont_1": 0.3, "untaught_order_6": -0.4,
            "untaught_cont_6": -0.2, "memory1_order_24": 0.4, "memory6_cont_18": 0.6,
            "forget_order_12": 0.4, "forget_order_18": 0.2, "forget_cont_18": 0.0,
            "adapt_12": 0.5, "adapt_back_24": 0.6, "unchanged_2": -0.6, "ratio_links_24": 1.05,
            "steady_links_24": 0.05, "steady_sparks_24": -0.2}  # fmt: skip
    assert {k: v[k] for k in want} == pytest.approx(want)
    lines = {k for h in whole.READ.values() for k in h}
    assert lines <= v.keys() and len(lines) == 4 + 6 + 6 + 10 + 4 + 12


@pytest.fixture
def quick(monkeypatch):
    """The same quantile, worked out once and not for every value."""
    monkeypatch.setattr(both.amount.weaker, "t_quantile", lru_cache(both.amount.weaker.t_quantile))


def day_rows(**changed):
    rows, beside = [], []
    for k in range(8):
        v = whole.values(day_seen(whole.Look()), whole.Look())
        row = {f"{x}_lasting": y + k / 1000 for x, y in v.items()}
        few = {}
        for a, (_, look) in whole.BESIDE.items():
            few |= {f"{x}_{a}": y + k / 1000 for x, y in whole.values(day_seen(look), look).items()}
        few |= {x: -0.2 + k / 1000 for x in few if x.endswith("_brief")}
        few |= {f"{x}_24_stays": -0.2 + k / 1000
                for x in ("forget_order", "forget_cont", "steady_sparks")}  # fmt: skip
        row |= {x: y + k / 1000 for x, y in changed.items() if x in row}
        few |= {x: y + k / 1000 for x, y in changed.items() if x in few}
        rows.append({"topology": k, "usable": True, "lives": {}} | row)
        beside.append({"topology": k, "usable": True, "lives": {}} | few)
    return whole.verdict(rows, beside)


def test_the_words_of_the_day(quick):
    said = day_rows()["verdict"]
    assert {h: x["answer"] for h, x in said.items()} == dict.fromkeys(map(str, whole.READ), "yes")
    assert day_rows(forget_order_18_lasting=-0.1)["verdict"]["18"]["answer"] == "no"
    assert day_rows(steady_links_24_lasting=-0.0035)["verdict"]["24"]["answer"] == "undecided"
    assert day_rows(hz_low_24_lasting=0.5)["verdict"]["24"]["answer"] == "undecided"
    for passes, line, at in (
        ("memory1_order_6_brief", "memory1_order_6", "6"),
        ("memory6_cont_18_brief", "memory6_cont_18", "18"),
        ("forget_cont_24_stays", "forget_cont_12", "12"),
        ("steady_sparks_24_stays", "steady_sparks_24", "24"),
        ("untaught_order_2_lasting", "learn_order_2", "2"),
        ("unchanged_12_lasting", "adapt_12", "12"),
    ):
        said = day_rows(**{passes: 0.1})["verdict"][at]
        assert said["lines"][line] == "no use" and said["answer"] == "undecided"
    assert day_rows()["learn_order_24_lasting_less_off"][0] == pytest.approx(0)


# ---- experiment 8: cues that never come complete


def wobbling(form, hours=0.2, topology=11204, days=wobble.Wobble):
    u = days(23002, topology, form, *usable(topology), True)
    return u, used.born(u.seed, topology, form, hours)


def test_one_place_stays_away_each_time():
    u, life = wobbling(wobble.WAITS, 0.4)
    came, touch = {}, life.touch

    def noted(places, label):
        came.setdefault((life.g.t // used.BUSY_MS, label), set()).add(places)
        return touch(places, label)

    life.touch = noted
    u.everyday(life, 1)
    for block, which in ((0, 0), (1, 3)):
        cues = [c for c, _ in u.sets[which][:3]]
        parts = {tuple(p for p in c if p != away) for c in cues for away in c}
        assert came[block, "cue"] == parts
        assert came[block, "rest"] == {r for _, r in u.sets[which][:3]}


def test_a_born_unit_listens_to_what_its_cues_have_in_common():
    """One unit for each rest, all three places, two of them enough; else one for each mixture."""
    units = {}
    for form in (wobble.WAITS, whole.LASTING):
        u, life = wobbling(form)
        u.rounds(life, 1, False, 30, 0, 0)
        rests = [set(life.row[list(r)].tolist()) for _, r in u.sets[1][:3]]
        cues = [set(life.row[list(c)].tolist()) for c, _ in u.sets[1][:3]]
        units[form.listens] = [
            [s for s in life.at.values() if set(s.target.tolist()) == r] for r in rests
        ]
    for some, cue in zip(units[True], cues, strict=True):
        assert set(some[0].source.tolist()) == cue and some[0].source.need == 2
    assert sum(map(len, units[True])) < sum(map(len, units[False]))


def test_read_with_whole_cues_and_with_each_place_missing():
    u, life = wobbling(wobble.WAITS)
    for _ in range(2):
        u.teach(life, "LMR", 1)
    plain = whole.Whole(u.seed, u.topology, whole.LASTING, u.owner, u.who, True)
    x, was = u.look(life, 1), plain.look(life, 1)
    assert {k: x[k] for k in was} == was  # as in experiment 7
    one = [plain.brings(life, 1, i)["old"] for i in range(3)]
    assert x["part"]["old"] == pytest.approx(np.mean(one)) and len(set(one)) > 1
    assert x["part"]["runs_on"] != x["runs_on"]


def test_values_of_what_was_read_with_a_part():
    look, seen = whole.Look(), day_seen(whole.Look())
    plain = whole.values(seen, look)
    for k in [k for k in seen if not k.startswith(("field", "count"))]:
        seen[k] = {**seen[k], "part": {**seen[k], "old": seen[k]["old"] / 2}}
    v = whole.values(seen, look)
    assert plain.items() <= v.items()
    assert v["cont_part_taught_24"] == pytest.approx(plain["cont_taught_24"] / 2)
    assert v["order_part_six_18"] == plain["order_six_18"]
    assert v["cont_part_everyday_6"] == pytest.approx(0.3)


def test_who_hears_a_part_waits_and_is_silent_if_another_spoke():
    """Two of three places: late. All three: at once. And not at all after someone else."""
    first = {}
    for wait in (0.0, 12.0):
        u, life = wobbling(replace(wobble.WAITS, wait_ms=wait))
        u.rounds(life, 1, False, 20, 0, 0)
        cue, rest = u.sets[1][0]
        mine = next(s for s in life.at.values() if set(s.target) == set(life.row[list(rest)]))
        assert len(mine.source) == 3 and mine.source.need == 2
        life.run(1000)
        for n in (2, 3):
            g = used.twin(life).g
            t = g.t
            g.inject([(0, r, used.turn.CURRENT) for r in cue[:n]])
            times, units, _ = g.run(30)
            first[wait, n] = times[units == mine.unit].min() - t
    assert first[12.0, 3] == first[0.0, 3] <= first[0.0, 2] + 1
    assert 2 <= first[12.0, 2] - first[0.0, 2] <= 6


def test_ears_are_copied_with_what_they_need():
    x = listen.ears([3, 5, 9], 2)
    assert copy.deepcopy(x).need == 2 and x[:2].need == 2 and listen.ears([1], None).need is None


def test_the_forms_of_the_wobbling_day():
    waits = wobble.WAITS
    assert replace(waits, listens=False, wait_ms=0.0) == whole.LASTING
    forms = {a: f for a, (f, _) in wobble.BESIDE.items()}
    assert forms["listens"] == replace(waits, wait_ms=0.0) and forms["lasting"] == whole.LASTING
    assert forms["brief"] == replace(waits, lives_h=0)
    assert forms["stays"] == replace(waits, lives_h=8000)


def test_another_place_comes_instead_of_one():
    u, life = wobbling(swap.ALONE, 0.4, days=swap.Swap)
    came, touch = {}, life.touch

    def noted(places, label):
        came.setdefault(label, set()).add(places)
        return touch(places, label)

    life.touch = noted
    u.rounds(life, 1, False, 20, 0, 0)
    u.order(life, "LMR")
    cues = [set(c) for c, _ in u.sets[1][:3]]
    near = set(u.half(1))
    assert set().union(*cues) <= near and not near & {p for _, r in u.sets[1] for p in r}
    for c in came["cue"]:
        assert len(c) == 3 and set(c) <= near and max(len(set(c) & x) for x in cues) == 2
    assert {len(set(c) & set(both.order.PLACES["L"])) for c in came["order"]} == {0, 3}
    assert came["rest"] == {r for _, r in u.sets[1][:3]}


def test_read_with_another_place_instead():
    u, _ = wobbling(swap.ALONE, days=swap.Swap)
    cue = u.sets[1][0][0]
    u.near = u.half(1)
    assert u.part(cue, -1) == cue
    for away in range(3):
        x = u.part(cue, away)
        assert x == u.part(cue, away) and set(cue) - set(x) == {cue[away]} and len(x) == 3


def test_one_born_unit_for_each_rest():
    """With a wrong place each time others are born for the same rest, else."""
    n = {}
    for form in (swap.ALONE, wobble.WAITS):
        u, life = wobbling(form, 0.4, days=swap.Swap)
        u.rounds(life, 1, False, 50, 0, 0)
        says = [frozenset(s.target.tolist()) for s in life.at.values()]
        n[form.alone] = len(says)
        if form.alone:
            assert len(set(says)) == len(says)
            own = {frozenset(life.row[list(r)].tolist()) for _, r in u.sets[1][:3]}
            assert own <= set(says)
    assert n[True] < n[False]


@pytest.mark.parametrize("lets_off", [True, False])
def test_a_cue_that_may_be_anothers(lets_off):
    """Three cues alike: 0 1 2 and 1 2 3 share what came, 0 1 2 has an old and a new rest."""
    _, life = wobbling(replace(swap.ALONE, lets_off=lets_off))
    hears = {"old": (0, 1, 2), "new": (0, 1, 2), "other": (1, 2, 3)}
    says = {"old": 9, "new": 12, "other": 6}
    at = {
        n: SimpleNamespace(
            unit=i,
            source=listen.ears(life.row[list(hears[n])], 2),
            target=life.row[says[n] : says[n] + 3],
            fired=[],
        )
        for i, n in enumerate(hears)
    }
    life.at, life.hinder = {s.unit: s for s in at.values()}, lambda spark, on: None

    def comes(rest):
        life.judge(life.row[[1, 2]].tolist(), life.row[[rest, rest + 1, rest + 2]])
        return {n: round(life.held.get(s.unit, 0.0), 1) for n, s in at.items()}

    assert comes(6) == {"old": 0.3 * (not lets_off), "new": 0.3 * (not lets_off), "other": -0.3}
    life.held = {}
    assert comes(12) == {"old": 0.3, "new": -0.3, "other": 0.3 * (not lets_off)}


def test_who_is_held_back_is_silent_if_one_with_the_same_ears_spoke_first():
    """Held back it says the same 7 ms later, whoever else spoke; nothing, if that was one that
    listens to the same places."""
    u, life = wobbling(swap.ALONE)
    u.rounds(life, 1, False, 20, 0, 0)
    cue, rest = u.sets[1][0]
    mine = next(s for s in life.at.values() if set(s.target) == set(life.row[list(rest)]))
    other = next(s for s in life.at.values() if s is not mine)
    life.run(1000)
    reach = life.birth.reach * life.birth.threshold / mine.source.need
    first = {}
    for held in (False, True):
        for too in ("nobody", "other ears", "same ears"):
            x = used.twin(life)
            x.hinder(x.at[mine.unit], held)
            if too == "same ears":
                n = len(mine.source)
                links = (np.array(mine.source), np.full(n, reach), np.full(n, 3.0))
                x.g.rewire(other.unit, links, 20.0)
                x.g.full(other.unit, 0.0)
            t = x.g.t
            x.g.inject([(0, r, used.turn.CURRENT) for r in cue])
            x.g.receptors = [*x.g.receptors, other.unit]
            x.g.inject([(5, 16, used.turn.CURRENT)] * (too == "other ears"))
            times, units, _ = x.g.run(40)
            assert (other.unit in units) == (too != "nobody")
            first[held, too] = [*(times[units == mine.unit] - t)][:1]
    assert first[False, "nobody"] == first[False, "other ears"] == first[False, "same ears"]
    assert first[True, "nobody"][0] - first[False, "nobody"][0] in (6, 7, 8)
    assert first[True, "other ears"] == first[True, "nobody"]
    assert first[True, "same ears"] == []


def test_the_forms_of_the_day_with_a_wrong_place():
    bare = replace(swap.ALONE, alone=False, lets_off=False, shy=False)
    assert bare == wobble.WAITS == swap.BESIDE["waits"][0]
    assert swap.BESIDE["brief"][0] == replace(swap.ALONE, lives_h=0)
    assert swap.BESIDE["stays"][0] == replace(swap.ALONE, lives_h=8000)


@pytest.mark.parametrize("name", ["whole.py", "wobble.py", "swap.py"])
def test_the_programs_of_the_day_start(name):
    """Alone, and not after what this file imports."""
    of = Path(whole.__file__).with_name(name)
    done = subprocess.run([sys.executable, of, "-h"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
