from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Runner and stimuli live under scripts/ so the frozen src/sparkbrain runtime
# inventory (G0 / M1 source contracts) stays unchanged.
sys.path.insert(0, str(ROOT / "scripts"))

from somatosensory_worlds import SomatoWorldConfig, make_somato_episode  # noqa: E402

SPEC = importlib.util.spec_from_file_location(
    "sense_to_ignition_runner", ROOT / "scripts/exploratory_sense_to_ignition.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _episode(stimulus: str, seed: int = 3) -> object:
    return make_somato_episode(seed=seed, index=0, stimulus=stimulus, config=SomatoWorldConfig())


def test_order_code_reads_stroke_direction():
    assert runner.order_code(_episode("stroke_forward")) == [1.0, 0.0]
    assert runner.order_code(_episode("stroke_backward")) == [0.0, 1.0]
    # A single tap has no direction: withheld as a zero vector.
    assert runner.order_code(_episode("tap_left")) == [0.0, 0.0]


def test_raster_shape_and_mass():
    episode = _episode("stroke_forward")
    out = runner.raster(episode, 0.0)
    assert len(out) == runner.SKIN_LENGTH * runner.PROTOCOL["raster"]["bins"]
    assert abs(sum(out) - sum(p.magnitude for p in episode.pulses)) < 1e-9


def test_stream_plans_are_balanced_and_drop_only_wind():
    for name, spec in runner.PROTOCOL["streams"].items():
        plan = runner.stream_plan(name)
        strokes = [row for row in plan if not row["noise"]]
        assert len(strokes) == len(spec["blocks"]) * spec["block"]
        forward = sum(row["regime"] == "motif_x" for row in strokes)
        assert forward * 2 == len(strokes)
        for row in plan:
            assert row["drop"] == (name == "wind_dropped" and row["noise"])
            if row["noise"]:
                assert row["motif"] == "wind"


def test_evidence_mapping_matches_decision_adapter():
    rng = random.Random(1)
    for _ in range(50):
        p = rng.random()
        events = runner.ead.evidence_events(p)
        if abs(2 * p - 1) < runner.PROTOCOL["engine"]["confidence_tau"]:
            assert events is None
        else:
            assert events is not None
            assert events[0][1] == -events[1][1]
            assert (events[0][1] > 0) == (p >= 0.5)
