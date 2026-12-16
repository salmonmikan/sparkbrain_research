from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "exploratory_cross_window_carrier", ROOT / "scripts/exploratory_cross_window_carrier.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
sys.modules["exploratory_cross_window_carrier"] = runner
SPEC.loader.exec_module(runner)


def test_delayed_cue_truth_is_cue_and_probe_is_fixed():
    trials = runner.plan("delayed_cue", teaching=False)
    assert len(trials) == 24
    assert {t["probe"] for t in trials} == {"backward"}
    assert all(t["truth"] == t["cue"] for t in trials)
    assert [trials[i * 6]["cue"] for i in range(4)] == ["forward", "backward"] * 2


def test_context_probe_blocks_need_both_windows():
    trials = runner.plan("context_probe", teaching=False)
    for block in range(4):
        rows = [t for t in trials if t["block"] == block]
        assert len({t["truth"] for t in rows}) == 1
        assert len({t["cue"] for t in rows}) == 2
        assert len({t["probe"] for t in rows}) == 2
    teaching = runner.plan("context_probe", teaching=True)
    combos = {(t["cue"], t["probe"]) for t in teaching}
    assert len(combos) == 4


def test_raw_history_features_and_engine_plan():
    trial = {"cue": "forward", "probe": "backward", "truth": "action_b", "block": 0, "trial": 0}
    assert runner.features("R_now", trial, None) == [0.0, 1.0]
    assert runner.features("R_hist_lin", trial, None) == [1.0, 0.0, 0.0, 1.0]
    assert runner.features("R_hist_conj_swap", trial, None) == [0.0, 1.0, 0.0, 0.0]
    rows = runner.engine_plan([trial])
    assert [r["decision"] for r in rows] == [False, True]
    assert rows[1]["truth"] == "action_b"


def test_simulation_runs_on_one_continuous_timeline(monkeypatch):
    monkeypatch.setitem(runner.PROTOCOL, "teaching_trials", 2)
    monkeypatch.setitem(runner.PROTOCOL, "blocks", 1)
    monkeypatch.setitem(runner.PROTOCOL, "trials", 2)
    monkeypatch.setitem(runner.PROTOCOL, "warm_ms", 50.0)
    monkeypatch.setitem(runner.PROTOCOL, "iti_ms", 20.0)
    out = runner.simulate("weak", 1, "delayed_cue", 30.0)
    assert len(out["teaching"]["counts"]) == 2
    assert len(out["evaluation"]["counts"]) == 2
    assert all(len(c) == 128 for c in out["evaluation"]["counts"])
    assert sum(sum(c) for c in out["evaluation"]["counts"]) > 0


def test_summary_skips_primary_comparisons_not_in_the_run():
    rows = []
    infos = {}
    for arm in runner.ARMS:
        rows.append(
            {
                "task": "delayed_cue",
                "gap_ms": 30.0,
                "arm": arm,
                "seed": 1,
                "episode": 0,
                "decision_point": True,
                "decision": "withheld",
                "emitted": False,
                "belief": None,
                "truth": "forward",
                "ignitions": [],
            }
        )
    infos["1|delayed_cue|30.0"] = {arm: {"readout_accuracy": None} for arm in runner.ARMS}
    summary = runner.summarize(rows, infos)
    assert all("skipped" in v for v in summary["primary"].values())
