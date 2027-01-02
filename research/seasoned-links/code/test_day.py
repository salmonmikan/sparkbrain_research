"""The chains, the shares and the lines of experiment 1, without a living field."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import day

# isort: split
import links


def test_chains_keep_the_ways_apart():
    for seed in range(20):
        c = links.chains(seed)
        sets = [set(p) for k in "AMBC" for p in c[k]]
        assert all(len(s) == 3 for s in sets)
        assert max(len(x & y) for i, x in enumerate(sets) for y in sets[:i]) <= 1
        for a, m, b in zip(c["A"], c["M"], c["B"], strict=True):
            assert not (set(a) | set(b)) & set(m)
        for m, like in zip(c["M"], c["like"], strict=True):
            assert len(like) == 3 and len(set(m) & set(like)) == 2


def test_came_counts_two_of_three_places_at_the_right_time(monkeypatch):
    c = links.chains(3)
    h = np.zeros((3, links.STEPS, 16, links.TRIES))
    for i in range(3):
        h[i, 0, list(c["M"][i])] = 1
        h[i, 1, list(c["B"][i])[:2], :6] = 2  # half of the tries
        h[i, 2, c["C"][i][0]] = 5  # one place only
    monkeypatch.setattr(links, "hits", lambda *a, **k: h)
    got = day.came(None, c, 0)
    assert got["B"][0] == "1" * 6 + "0" * 6 and len(got["B"]) == 9
    assert day.shares(got) == {"M": [1, 0], "B": [0.5, 0], "C": [0, 0]}


def test_shares_are_counted_again_from_the_tries():
    tries = {w: ["110", "000", "000"] * 3 for w in "MBC"}
    row = {"topology": 1, "arm": {r: day.shares(tries) for r in day.READS}}
    row["arm"]["tries"] = dict.fromkeys(day.READS, tries)
    day.counted([row])
    row["arm"]["cut"] = {"M": [0, 0], "B": [0, 0], "C": [0, 0]}
    with pytest.raises(SystemExit):
        day.counted([row])


def rows(**over: float) -> list[dict]:
    rng = np.random.default_rng(0)
    lead = {"turns_0": 0.6, "turns_18": 0.6, "turns_24": 0.6, "late": 0.6, "far": 0.6,
            "three_24": 0.6} | over  # fmt: skip
    arms = (*lead, "before_0", "before_24", "far_back", "back_24", "one_24", "three_back_24",
            "alike_24")  # fmt: skip

    def one(arm: str) -> dict:
        def what(x: float) -> dict:
            return {w: [x + rng.normal(0, 0.05) + 0.1, 0.1] for w in "MBC"}

        return {"sparks": 20, "as_is": what(lead.get(arm, 0)), "bare": what(0), "cut": what(0)}

    return [{"topology": t, "usable": True} | {a: one(a) for a in arms} for t in range(32)]


def test_lines():
    assert all(day.verdict(rows())["verdict"].values())
    for arm, line in (("turns_24", "links"), ("far", "far"), ("late", "lasts"),
                      ("three_24", "three")):  # fmt: skip
        said = day.verdict(rows(**{arm: 0.0}))["verdict"]
        assert said[line] is not True
    said = day.verdict(rows(turns_24=0.0))["verdict"]
    assert said["by_direction"] is not True and said["through_middle"] is not True
