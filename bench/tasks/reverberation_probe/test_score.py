"""Checks of the shared scorer on made-up spikes.

Not under ``tests/``, so CI does not collect it. Run by hand:
``python -m pytest bench/tasks/reverberation_probe/test_score.py``
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_inputs  # noqa: E402
import score  # noqa: E402

N = 40


def _write(tmp: Path, variant: str, spikes_for) -> tuple[Path, Path]:
    events, episodes = make_inputs.build(variant)
    inputs = tmp / variant
    inputs.mkdir()
    with (inputs / "episodes.jsonl").open("w") as fh:
        for ep in episodes:
            fh.write(json.dumps(ep) + "\n")
    path = tmp / f"{variant}.jsonl.gz"
    with gzip.open(path, "wt") as fh:
        for ep in episodes:
            fh.write(json.dumps({"episode": ep["episode"], "n_units": N, "spikes": spikes_for(ep)}))
            fh.write("\n")
    return inputs, path


def _noise(ep: dict) -> list:
    # the same background for every episode of a seed, like a shared noise seed
    return [[100.0 * k + ep["seed"], (k * 7 + ep["seed"]) % N] for k in range(60)]


def test_no_effect_scores_as_nothing(tmp_path: Path) -> None:
    m = score.score(*_write(tmp_path, "afterglow", _noise))
    assert m["lifetime_ms"] == 0.0
    assert m["spread_after_fraction"] == 0.0
    assert m["content_after_accuracy"] == 0.5  # all ties: chance
    assert m["runaway_fraction"] == 0.0


def test_lasting_direction_specific_firing_is_seen(tmp_path: Path) -> None:
    end = make_inputs.WARM_MS + make_inputs.STROKE_MS

    def spikes(ep: dict) -> list:
        out = _noise(ep)
        if ep["label"] in ("forward", "backward"):
            units = range(0, 10) if ep["label"] == "forward" else range(10, 20)
            for step in range(20):  # 200 ms of extra firing after the stroke
                out += [[end + 30.0 + 10 * step, u] for u in units]
        return out

    m = score.score(*_write(tmp_path, "afterglow", spikes))
    assert 200.0 <= m["lifetime_ms"] <= 240.0
    assert m["spread_after_fraction"] == 10 / N
    assert m["spread_new_fraction"] == 10 / N
    assert m["content_after_accuracy"] == 1.0


def test_probe_carries_what_came_before(tmp_path: Path) -> None:
    probe = make_inputs.WARM_MS + make_inputs.STROKE_MS + make_inputs.GAP_MS

    def spikes(ep: dict) -> list:
        out = _noise(ep)
        if ep["label"] != "none":
            units = range(0, 5) if ep["label"] == "forward" else range(5, 10)
            out += [[probe + 10.0 + k, u] for u in units for k in range(3)]
        return out

    m = score.score(*_write(tmp_path, "cut_in", spikes))
    assert m["content_probe_accuracy"] == 1.0
    assert m["probe_novel_fraction"] == 5 / N


def test_stream_lags_and_runaway(tmp_path: Path) -> None:
    order = make_inputs.stream_order()
    starts = [make_inputs.WARM_MS + k * 396.0 for k in range(len(order))]

    def spikes(ep: dict) -> list:
        out = _noise(ep)
        if ep["kind"] == "stimulus":
            for k in range(1, len(order)):
                units = range(0, 5) if order[k - 1] == "forward" else range(5, 10)
                out += [[starts[k] + 20.0, u] for u in units]
        if ep["seed"] == 0 and ep["kind"] == "control":
            # 60 ms of all units firing, inside a gap (outside every response window)
            out += [[starts[5] + 200.0 + t, u] for t in range(60) for u in range(N)]
        return out

    m = score.score(*_write(tmp_path, "stream", spikes))
    assert m["content_lag1_accuracy"] == 1.0
    assert 0.0 <= m["content_lag2_accuracy"] <= 1.0
    assert m["runaway_fraction"] == 1 / (2 * len(make_inputs.SEEDS))
