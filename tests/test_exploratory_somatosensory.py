from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

from sparkbrain.v05.contracts import ActivityPattern

ROOT = Path(__file__).resolve().parents[1]
# The stimuli live under scripts/ so the frozen src/sparkbrain runtime
# inventory (G0 / M1 source contracts) stays unchanged.
sys.path.insert(0, str(ROOT / "scripts"))

from somatosensory_worlds import (  # noqa: E402
    STIMULI,
    STROKE_POSITIONS,
    SomatoWorldConfig,
    make_somato_episode,
    somato_schedule,
)

SPEC = importlib.util.spec_from_file_location(
    "somatosensory_runner", ROOT / "scripts/exploratory_somatosensory.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _pattern(units: list[int], bins: list[int]) -> ActivityPattern:
    return ActivityPattern("p", 0.0, 1.0, tuple(units), tuple(bins), tuple(sorted(set(units))),
                           len(units))


def test_fast_timing_similarity_matches_original_exactly():
    rng = random.Random(7)
    original = runner._ORIGINAL_TIMING_SIMILARITY
    checked = 0
    for _ in range(3000):
        n = rng.randint(0, 9)
        k = rng.randint(0, 9)
        alphabet = rng.randint(1, 4)
        long_units = [rng.randrange(alphabet) for _ in range(n)]
        long_bins = sorted(rng.randrange(12) for _ in range(n))
        if rng.random() < 0.5 and n:
            picks = sorted(rng.sample(range(n), rng.randint(0, n)))
            short_units = [long_units[i] for i in picks]
        else:
            short_units = [rng.randrange(alphabet) for _ in range(k)]
        short_bins = sorted(rng.randrange(12) for _ in range(len(short_units)))
        left, right = _pattern(long_units, long_bins), _pattern(short_units, short_bins)
        for a, b in ((left, right), (right, left)):
            assert runner.fast_timing_similarity(a, b) == original(a, b)
            checked += 1
    assert checked == 6000


def test_strokes_share_positions_and_timing_mass_and_differ_only_in_order():
    cfg = SomatoWorldConfig(noise_events=0)
    fwd = make_somato_episode(seed=1, index=0, stimulus="stroke_forward", config=cfg)
    back = make_somato_episode(seed=1, index=0, stimulus="stroke_backward", config=cfg)
    fx = [p.location[0] for p in fwd.pulses]
    bx = [p.location[0] for p in back.pulses]
    assert fx == list(STROKE_POSITIONS)
    assert bx == list(reversed(STROKE_POSITIONS))
    assert [p.time_ms for p in fwd.pulses] == [p.time_ms for p in back.pulses]
    assert sum(p.magnitude for p in fwd.pulses) == sum(p.magnitude for p in back.pulses)


def test_none_has_only_background_noise_and_hash_arm_drops_location():
    ep = make_somato_episode(seed=2, index=3, stimulus="none")
    assert ep.pulses and all(p.source_id == "background-noise" for p in ep.pulses)
    hashed = make_somato_episode(
        seed=2, index=3, stimulus="wind", config=SomatoWorldConfig(use_location=False)
    )
    assert all(p.location is None for p in hashed.pulses)


def test_schedule_is_deterministic_and_balanced():
    a = somato_schedule(seed=4, rounds=3)
    b = somato_schedule(seed=4, rounds=3)
    assert [e.episode_id for e in a] == [e.episode_id for e in b]
    assert sorted(e.stimulus for e in a) == sorted(list(STIMULI) * 3)
    assert all(x.pulses[0].time_ms >= 0 for x in a if x.pulses)
