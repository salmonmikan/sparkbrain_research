import amount
import amount_where
import numpy as np
import order


def test_shares_before_learning_match_the_field_and_do_not_depend_on_direction() -> None:
    f = order.Field(order.FieldPhysics(inhibition=2.0), 0, 1, 51)
    keys = sorted((int(s), int(t)) for s, t, w in zip(f.src, f.dst, f.w, strict=True) if w > 0)
    start = {(int(s), int(t)): w for s, t, w in zip(f.src, f.dst, f.w, strict=True)}
    owner = np.arange(f.n) % 4
    w = np.array([start[k] for k in keys])
    n = len(amount.CONDITIONS) - 1
    raw = {
        "owner": owner,
        "inhibition": np.array(2.0),
        "weights": np.broadcast_to(w, (n, 2, len(w))),
    }
    got = amount_where.links(raw, {"L": 0, "M": 1, "R": 2}, 51)
    # nothing was learned here, so every amount shows the field it started from
    for k in ("self", "onward", "back"):
        for name in amount.NAMES:
            assert np.isclose(got[f"{k}_{name}"], got[f"{k}_before"])
    # both orders together hold every neighbouring pair once each way
    assert np.isclose(got["onward_before"], got["back_before"])
    into = [sum(start[k] for k in keys if owner[k[1]] == p) for p in range(3)]
    own = [sum(start[k] for k in keys if owner[k[0]] == owner[k[1]] == p) for p in range(3)]
    assert np.isclose(got["self_before"], np.mean(np.array(own) / into))
