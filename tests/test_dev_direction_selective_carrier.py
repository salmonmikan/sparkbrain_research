from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "dev_direction_selective_carrier", ROOT / "scripts/dev_direction_selective_carrier.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
sys.modules["dev_direction_selective_carrier"] = runner
SPEC.loader.exec_module(runner)


def _weights(r):
    return {k: e.weight for k, e in r.field.connections.items()}


def test_boost_touches_only_chosen_edges_and_controls_match_count():
    base = runner.boosted_runner("baseline", 1, {"forward": [], "backward": []})
    positive = sorted(k for k, w in _weights(base).items() if w > 0)
    chosen = {"forward": [positive[0], positive[1]], "backward": [positive[2]]}
    sel = runner.boosted_runner("selective", 1, chosen)
    rnd = runner.boosted_runner("random", 1, chosen)
    b, s, r = _weights(base), _weights(sel), _weights(rnd)
    changed_s = [k for k in b if abs(s[k] - b[k]) > 1e-12]
    changed_r = [k for k in b if abs(r[k] - b[k]) > 1e-12]
    assert sorted(changed_s) == sorted(positive[:3])
    assert len(changed_r) == 3
    for k in changed_s:
        assert abs(s[k] - b[k] * runner.PROTOCOL["boost"]) < 1e-9


def test_loop_adds_reverse_edges_and_random_loop_matches_count():
    base = runner.boosted_runner("baseline", 1, {"forward": [], "backward": []})
    w = _weights(base)
    pair = next(k for k, v in sorted(w.items()) if v > 0 and w.get((k[1], k[0]), 0) > 0)
    chosen = {"forward": [pair], "backward": []}
    loop = _weights(runner.boosted_runner("selective_loop", 1, chosen))
    changed = sorted(k for k in w if abs(loop[k] - w[k]) > 1e-12)
    assert changed == sorted([pair, (pair[1], pair[0])])
    assert runner.loop_edge_count(base, chosen) == 2
    rnd = _weights(runner.boosted_runner("random_loop", 1, chosen))
    assert sum(abs(rnd[k] - w[k]) > 1e-12 for k in w) == 2
