"""Small try 4 leaves the middle memory out, and nothing else."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chain  # first: it puts the shared code on the path

# isort: split
import unlinked


def test_only_memory_2_is_left_out():
    for pair, gone in (("X", {"MB", "ND"}), ("Y", {"MB", "ND"})):
        assert {"".join(w[1:3]) for w in chain.ways(pair)} == gone
        full, got = chain.lessons("turns", pair, 3), unlinked.lessons(pair, 3)
        assert got == [x for x in full if x not in gone]
        assert len(got) == 80 and not set(got) & gone
