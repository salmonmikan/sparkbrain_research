from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "assembly_memory", ROOT / "scripts/exploratory_assembly_memory.py"
)
assert SPEC and SPEC.loader
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_delayed_cue_truth_is_the_cue_and_only_probe_is_asked():
    plan = runner.build_plan("delayed_cue", teaching=False)
    assert len(plan) == 4 * 6 * 3
    decisions = [row for row in plan if row["decision"]]
    assert len(decisions) == 24
    for i in range(0, len(plan), 3):
        cue, gap, probe = plan[i : i + 3]
        assert not cue["decision"] and not gap["decision"]
        assert gap["motif"] is None
        assert probe["motif"] == "probe_1"
        assert probe["truth"] == cue["motif"]
    # cue class alternates by block
    assert [plan[i * 18]["motif"] for i in range(4)] == ["motif_x", "motif_y"] * 2


def test_context_probe_is_xor_and_not_solvable_from_one_window():
    plan = runner.build_plan("context_probe", teaching=False)
    pairs = [(plan[i], plan[i + 1]) for i in range(0, len(plan), 2)]
    for context, probe in pairs:
        assert probe["truth"] == runner.xor_truth(context["motif"], probe["motif"])
    for block in range(4):
        block_pairs = [p for p in pairs if p[1]["block"] == block]
        assert len({p[1]["truth"] for p in block_pairs}) == 1
        # within a block, neither the context nor the probe alone is constant
        assert len({p[0]["motif"] for p in block_pairs}) == 2
        assert len({p[1]["motif"] for p in block_pairs}) == 2


def test_rule_reversal_flips_every_twelve_windows():
    plan = runner.build_plan("rule_reversal", teaching=False)
    assert len(plan) == 48
    assert [row["rule"] for row in plan[::12]] == [1, 2, 1, 2]
    for row in plan:
        assert row["truth"] == runner.rule_truth(row["motif"], row["rule"])
    teaching = runner.build_plan("rule_reversal", teaching=True)
    assert {row["rule"] for row in teaching} == {1}


def test_online_table_recency_weighting():
    table = runner.OnlineTable(("action_a", "action_b"))
    assert table.probability([1.0, 0.0]) is None
    for _ in range(4):
        table.update([1.0, 0.0], "action_a")
    assert table.probability([1.0, 0.0]) > 0.8
    table.update([1.0, 0.0], "action_b")
    table.update([1.0, 0.0], "action_b")
    after = table.probability([1.0, 0.0])
    assert after < 0.6  # recent outcomes dominate under decay 0.8


def test_uninformative_readout_emits_no_evidence():
    rows = [[1.0, 0.0], [0.0, 1.0]] * 8
    targets = [1, 1, 0, 0] * 4  # unrelated to the features
    model = runner.fit_readout(rows, targets)
    assert model["teaching_accuracy"] <= 0.6
    assert model["target_confidence"] < runner.PROTOCOL["engine"]["confidence_tau"]
    assert model["teaching_confidence"] == 0.0


def test_informative_readout_is_calibrated_to_0_8():
    rows = [[1.0, 0.0]] * 8 + [[0.0, 1.0]] * 8
    model = runner.fit_readout(rows, [1] * 8 + [0] * 8)
    assert model["teaching_accuracy"] == 1.0
    assert abs(model["teaching_confidence"] - 0.8) < 1e-6


def test_outer_product_encodes_conjunction():
    x, y = [1.0, 0.0], [0.0, 1.0]
    codes = {tuple(runner.outer(a, b)) for a in (x, y) for b in (x, y)}
    assert len(codes) == 4
