"""Hand-run checks: python -m pytest research/rule-reversal/code/test_exp9.py"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp3 import live  # noqa: E402
from exp9 import ARMS, HERE, PLANS  # noqa: E402
from scene import stimuli  # noqa: E402
from voice import Voice  # noqa: E402

SEED = 7
SMALL = replace(HERE, visits=40, turns=16, after=(0, 1))


class Heard(Voice):
    """Writes down every touch."""

    log: list[tuple[tuple[int, ...], str]] = []

    def touch(self, places: tuple[int, ...], label: str) -> dict[str, Any]:
        self.log.append((tuple(places), label))
        return super().touch(places, label)


def lived(gone: int) -> tuple[dict[str, Any], list[tuple[tuple[int, ...], str]]]:
    Heard.log = []
    row = live(SEED, "plain", replace(SMALL, gone=gone), SEED, ARMS, Heard)
    return row, Heard.log


def test_away_and_here_differ_only_while_it_is_away() -> None:
    assert PLANS["away"] == replace(HERE, gone=80) and PLANS["here"] == replace(
        HERE, arms=("plain", "voice")
    )
    (away, there), (here, stays) = lived(8), lived(0)
    was, now = away["where"], here["where"]
    assert was[:8] == now[:8] and was[16:] == now[16:] and was[16] == 0
    assert 0 not in was[8:16] and 0 in now[8:16]
    each = len(there) // 40  # touches in a visit
    assert there[: 8 * each] == stays[: 8 * each] and there[16 * each :] == stays[16 * each :]


def test_only_scene_0_changes_and_to_the_other_rest() -> None:
    row, log = lived(8)
    pairs, _ = stimuli(SEED, 4, True)
    each = len(log) // 40
    for v, scene in enumerate(row["where"]):
        mine = [x for x in log[v * each : (v + 1) * each] if not x[1].startswith("scene")]
        for (cue, _), (rest, label) in zip(mine[::2], mine[1::2], strict=True):
            i = int(label[1])
            own = tuple(pairs[3 * scene + i][1])
            assert cue == tuple(pairs[i][0])
            assert (rest != own) == (scene == 0 and v >= 16)
            assert rest in {tuple(pairs[3 * s + i][1]) for s in range(4)}


def test_it_is_read_after_so_many_visits_to_scene_0() -> None:
    row, _ = lived(8)
    seen = [row["where"][16 : t["visits"]].count(0) for t in row["tests"][:-1]]
    assert seen == [0, 1] and [t["visits"] for t in row["tests"]][-1] == 40
