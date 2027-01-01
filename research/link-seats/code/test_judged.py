"""A line that was not decided is kept as null, not as a miss."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import judged


def test_the_three_words():
    verdict = {"a": "met", "b": "missed", "c": "undecided", "answer": {"told": "both"}}
    assert judged.lines(verdict) == {"a": True, "b": False, "c": None}
