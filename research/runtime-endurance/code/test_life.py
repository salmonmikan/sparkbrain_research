"""Run by hand: python -m pytest research/runtime-endurance/code/test_life.py

Life against the runtime itself: every spike of the field, every weight, every use, every Spark.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent)]

import day  # noqa: E402
from life import ARMS, Life  # noqa: E402

from sparkbrain.runtime import FieldPhysics, LiveField, pair  # noqa: E402

SECONDS = int(os.environ.get("SECONDS", "90"))  # of field time, for each arm


class Loud(Life):
    """Keeps every spike, also those during ``pair``."""

    got: list[tuple[float, int]]

    def run(self, ms: int, *, every: bool = True) -> list[tuple[float, int]]:
        self.got = getattr(self, "got", []) + (new := super().run(ms, every=True))
        return new


@pytest.mark.skipif(sys.version_info < (3, 12), reason="sum() of floats differs before 3.12")
@pytest.mark.parametrize("name", ARMS)
@pytest.mark.parametrize(("seed", "topology", "width"), [(3, 41, 16), (4, 7, 16), (5, 11, 32)])
def test_it_is_the_runtime(
    monkeypatch: pytest.MonkeyPatch, name: str, seed: int, topology: int, width: int
) -> None:
    arm = ARMS[name]
    monkeypatch.setattr(Life, "width", width)
    live = LiveField(FieldPhysics(width=width), noise_seed=seed, topology_seed=topology,
                     mechanisms=arm.mechanisms())  # fmt: skip
    life = Loud(arm, seed, topology)
    rng = np.random.default_rng(seed)
    drawn = [tuple(sorted(rng.choice(width, 3, replace=False).tolist())) for _ in range(24)]
    pairs = list(zip(drawn[::2], drawn[1::2], strict=True))
    most = 0

    def run(ms: int) -> None:
        theirs = [s for _ in range(ms) for s in live.step()]
        mine = [s for s in life.run(ms, every=True) if s[1] < 8 * width]
        assert mine == theirs

    while live.t < SECONDS * 1000:
        quiet = 0.5 < live.t / (SECONDS * 1000) < 0.7  # long enough for some Sparks to go
        if not quiet:
            i = int(rng.integers(4)) if rng.random() < 0.8 else int(rng.integers(12))
            live.inject(pair(*pairs[i]))
            life.got = []
            life.pair(pairs[i])
            assert [s for s in life.got if s[1] < 8 * width] == [
                s for _ in range(26) for s in live.step()
            ]
        run(int(rng.integers(300, 1500)))
        if arm.birth:
            most = max(most, len(life.sparks))
    w, use, src, dst, base = life.state()
    for i, e in enumerate(live.field.connections.values()):
        assert e.weight == w[i]
    assert [live.field.units[u].base_threshold for u in range(8 * width)] == base.tolist()
    if arm.rule:
        its = dict(zip(live.mechanisms[0].keys, live.mechanisms[0].use, strict=True))
        assert all(use[i] == its[k] for i, k in enumerate(life.keys) if k in its)
    if arm.birth:
        birth = live.mechanisms[1]
        assert birth.born == life.born > 3 and most > 2
        assert [s.number for s in birth.sparks] == [s.number for s in life.sparks]
        for a, b in zip(birth.sparks, life.sparks, strict=True):
            assert (a.source, a.target, a.lag, a.enough) == (b.source, b.target, b.lag, b.enough)
            assert a.fired == b.fired and a.cue == b.cue
            at = np.nonzero(src == b.unit)[0]
            weight = dict(zip(dst[at].tolist(), w[at].tolist(), strict=True))
            assert [weight[u] for u in b.target] == a.weight


def test_a_copy_goes_its_own_way_and_leaves_the_life_alone() -> None:
    one, two = Life(ARMS["full"], 5), Life(ARMS["full"], 5)
    for life in (one, two):
        life.run(1000)
        life.pair(((1, 2, 3), (9, 10, 11)))
    twin = one.copy(9, learns=True)
    twin.run(500)  # one birth per 100 ms
    twin.pair(((4, 5, 6), (12, 13, 14)))
    twin.run(3000)
    assert twin.born == 2 and one.born == 1
    assert one.run(3000, every=True) == two.run(3000, every=True)


def test_saved_lives_are_reused_only_for_the_same_length_and_set(tmp_path: Path) -> None:
    lives = Path(__file__).resolve().parents[1] / "results/exp1/lives"
    (tmp_path / "lives").mkdir()
    for name in ("full_12100", "full_12101", "refill_12100"):
        shutil.copy(lives / f"{name}.json.gz", tmp_path / "lives")
    files = [tmp_path / "lives/full_12100.json.gz"]
    with pytest.raises(SystemExit):
        day.summarize(tmp_path, files, 1, "")
    day.summarize(tmp_path, files, 24, "")
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert {k: v["wirings"] for k, v in summary.items()} == {"full": [12100]}
