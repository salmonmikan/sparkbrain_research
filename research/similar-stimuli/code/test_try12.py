import numpy as np
from blame import Blame, Blaming
from narrow import Entry, Narrow
from proven import Prove


def test_less_is_won_back_where_the_unit_was_misled() -> None:
    x = Blaming.__new__(Blaming)
    x.blame, x.of, x.taken = Blame(), {}, []
    x.prove = Prove(most=20.0)
    x.narrow = x.full = Narrow(down=0.25, up=0.5)
    one = np.ones(2)
    e = Entry(np.arange(2), one * 5, one.copy(), one.copy(), np.zeros(2, bool))
    for _ in range(5):
        e.wrong += 1
        x.lose(e, np.array([True, False]))
        for _ in range(7):
            e.right += 1
            x.gain(e, np.array([True, True]))
    assert e.now[0] < 0.8 < 1.2 < e.now[1]
    assert e.now.sum() <= e.born.sum() + 1e-9


def test_a_later_unit_inherits_no_blame() -> None:
    x = Blaming.__new__(Blaming)
    x.of = {}
    for n in (2, 3, 2, 3):  # each is gone before the next one is made
        one = np.ones(n)
        e = Entry(np.arange(n), one, one, one.copy(), np.zeros(n, bool))
        assert x.trace(e).tolist() == [0.0] * n
        x.trace(e)[:] = 1.0
        del e
