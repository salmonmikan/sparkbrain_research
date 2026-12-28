"""The shares add up to what was put in."""

import numpy as np
import pytest
from run import causes, causes_two_labs


@pytest.mark.parametrize("shared, world", [(0.0, 1.0), (1.0, 0.0), (1.0, 1.0), (2.0, 0.5)])
def test_two_opposite_worlds(shared, world):
    rng = np.random.default_rng(1)
    a, b, luck, r1, r2 = (rng.standard_normal(s) for s in (
        (4000, 1), (4000, 1), (8, 2, 4000, 1), (8, 2, 4000, 1), (8, 2, 4000, 1)))  # fmt: skip
    true = shared * a + world * np.stack([b, -b])[None] + luck
    x, y = true + 0.5 * r1, true + 0.5 * r2
    total = shared**2 + world**2 + 1 + 0.25
    assert np.allclose(causes(x), np.array([shared**2, world**2, 1.25]) / total, atol=0.04)
    want = np.array([shared**2, world**2, 1, 0.25]) / total
    assert np.allclose(causes_two_labs(x, y), want, atol=0.04)
