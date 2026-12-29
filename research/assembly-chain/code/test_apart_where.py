import amount
import apart
import apart_where
import numpy as np
import order
import relay


def test_sources_before_learning_match_the_field_and_add_up() -> None:
    src, dst, w = apart.links(51)
    owner = np.arange(128) % 5 - 1  # -1: no Assembly, 3: one that is not a taught place
    n = len(apart.CONDITIONS) - 1
    raw = {"owner": owner, "weights": np.broadcast_to(w, (n, 2, len(w)))}
    who = {"L": 0, "M": 1, "R": 2}
    got = apart_where.sources(raw, who, 51)
    for k in apart_where.SOURCES:  # nothing was learned here
        for name in apart.NAMES:
            assert np.isclose(got[f"from_{k}_{name}"], got[f"from_{k}_before"])

    def mean(come) -> float:
        into = [owner[dst] == p for p in range(3)]
        return float(np.mean([w[i & come(p)].sum() / w[i].sum() for p, i in enumerate(into)]))

    assert np.isclose(got["from_self_before"], mean(lambda p: owner[src] == p))
    assert np.isclose(got["from_others_before"], mean(lambda p: owner[src] == 3))
    assert np.isclose(got["from_none_before"], mean(lambda p: owner[src] == -1))


def test_counts_follow_the_chain_that_was_taught(monkeypatch) -> None:
    """Only the field taught LMR passes it on, and only when the left end is poked."""
    lmr = apart.CONDITIONS.index(("LMR", *apart.NAMES["group320"]))
    who = {"L": 0, "M": 1, "R": 2}

    def came_on(raw, c):
        x = np.zeros((2, len(order.POKES), 3, 4, relay.RUN_MS), bool)
        if c == lmr:
            for unit, ms in enumerate((10, 50, 90)):
                x[:, order.POKES.index("L"), :, unit, ms] = True
        return x

    monkeypatch.setattr(amount, "came_on", came_on)
    got = apart_where.counts({}, who)
    assert got["taught_group320"][-1] > 0
    assert got["reverse_group320"][-1] == got["taught_one320"][-1] == 0
    assert relay.WAYS["L"][0] == "LMR"
