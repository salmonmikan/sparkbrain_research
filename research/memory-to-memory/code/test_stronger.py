"""Only the meant kind of link is made stronger, and never an inhibitory one."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import stronger

LINKS = {(0, 1): 1.0, (1, 0): -1.0, (1, 5): 2.0, (5, 6): 3.0, (8, 9): 4.0}
NEW = np.array([[1, 5, 2.0, 3.0]])
PLACES = [np.array([0, 1]), np.array([5, 6])]


def test_plain_and_calm_keep_the_weights():
    for arm in ("plain", "calm"):
        assert stronger.scaled(arm, LINKS, NEW, PLACES) == LINKS


def test_new_links_only():
    for arm in ("new2", "new2+calm"):
        assert stronger.scaled(arm, LINKS, NEW, PLACES) == LINKS | {(1, 5): 4.0}


def test_links_inside_a_place_only():
    want = LINKS | {(0, 1): 1.5, (5, 6): 4.5}
    assert stronger.scaled("in1.5", LINKS, NEW, PLACES) == want
