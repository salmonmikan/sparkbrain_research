"""The altered middles and the lines of experiment 2, without a living field."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import clear
import near


def test_an_altered_middle_resembles_its_own_only():
    for seed in range(40):
        c = clear.chains(seed)
        if c is None:
            continue
        for i, like in enumerate(c["like"]):
            assert len(set(like)) == 3 and not set(like) & {
                p for k in "AB" for s in c[k] for p in s
            }
            assert [len(set(like) & set(m)) > 1 for m in c["M"]] == [j == i for j in range(3)]
            assert all(len(set(like) & set(x)) < 2 for x in c["like"][:i])


def rows(**over: float) -> list[dict]:
    rng = np.random.default_rng(0)
    lead = {"alike": 0.5, "alike_18": 0.5, "late": 0.5, "same": 0.6, "same_strict": 0.5} | over

    def one(arm: str) -> dict:
        def what(x: float) -> dict:
            return {w: [x + rng.normal(0, 0.05) + 0.1, 0.1] for w in "MB"}

        old = 0.1 if over.get("old") == 0 and arm == "same" else 1.0
        seen = {"as_is": what(lead.get(arm, 0)), "bare": what(0), "cut": what(0)}
        return {"sparks": 20, "old": old + rng.normal(0, 0.05)} | seen

    arms = (
        "alike_18",
        "late",
        "before",
        "alike",
        "strict",
        "back",
        "unlike",
        "same",
        "same_strict",
    )
    return [{"topology": t, "usable": True} | {a: one(a) for a in arms} for t in range(48)]


def test_lines():
    assert all(near.verdict(rows())["verdict"].values())
    broken = {"links": {"alike": 0.0}, "by_loose": {"strict": 0.5}, "by_direction": {"back": 0.5},
              "by_likeness": {"unlike": 0.5}, "lasts": {"late": 0.0},
              "same_unharmed": {"same": 0.2}, "old_unharmed": {"old": 0}}  # fmt: skip
    assert set(broken) == set(near.LINES)
    for line, over in broken.items():
        assert near.verdict(rows(**over))["verdict"][line] is not True
