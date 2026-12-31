"""research/ と bench/ の形を守るテスト（物差しはテストで守る）。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "sparkbrain_claims_tool", ROOT / "tools/claims.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


claims = _load_tool()


def test_repository_cards_and_claims_are_valid():
    problems = claims.Problems()
    themes = claims.load_all(problems)
    assert problems == []
    assert themes, "research/ にテーマが1つもありません"


def test_index_is_up_to_date():
    problems = claims.Problems()
    text = claims.render_index(claims.load_all(problems))
    assert (ROOT / "research/INDEX.md").read_text(encoding="utf-8") == text, (
        "python tools/claims.py index を実行してください"
    )


def test_agent_names_match_result_schema():
    schema = json.loads((ROOT / "bench/schema/result.schema.json").read_text(encoding="utf-8"))
    assert tuple(schema["properties"]["agent"]["enum"]) == claims.AGENTS


def _write_theme(root: Path, claims_text: str, replications_text: str = "") -> Path:
    theme = root / "demo-theme"
    theme.mkdir(parents=True)
    (theme / "CARD.md").write_text(
        '+++\nid = "demo-theme"\ntitle = "t"\nquestion = "q"\nagents = ["codex"]\n'
        'stage = "実験中"\nupdated = 2026-12-17\n+++\n# t\n',
        encoding="utf-8",
    )
    (theme / "claims.toml").write_text(claims_text, encoding="utf-8")
    if replications_text:
        (theme / "replications.toml").write_text(replications_text, encoding="utf-8")
    return theme


CLAIM = (
    '[[claim]]\nid = "C001"\nby = "codex"\ndate = 2026-12-17\nstatement = "s"\n'
    'metric = "accuracy_clean"\nvalue = 0.5\ntolerance = 0.02\n'
)


def _rep(by: str, value: float, kind: str = "") -> str:
    kind_line = f'kind = "{kind}"\n' if kind else ""
    return (
        f'[[replication]]\nclaim = "C001"\nby = "{by}"\n{kind_line}'
        f"date = 2026-12-17\nvalue = {value}\n"
    )


def _load_one(tmp_path, monkeypatch, claims_text, replications_text=""):
    monkeypatch.setattr(claims, "RESEARCH", tmp_path)
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    _write_theme(tmp_path, claims_text, replications_text)
    problems = claims.Problems()
    themes = claims.load_all(problems)
    return themes, problems


@pytest.mark.parametrize(
    ("replications", "record", "legacy"),
    [
        ("", "未実行", "提案"),  # 結果ファイルも再計算もない、数字だけの主張
        (_rep("codex", 0.51, "再実行"), "再計算一致", "提案"),  # 本人の再実行も数える
        (_rep("codex", 0.9, "再実行"), "不一致", "提案"),
        (_rep("codex", 0.51, "手入力"), "未実行", "提案"),  # 値だけでは一致にしない
        (_rep("codex", 0.9, "手入力"), "不一致", "提案"),  # 幅の外は誰のどんな記録でも残す
        # kind のない古い記録（2026-12 までの追試）。旧判定は履歴として読める
        (_rep("codex", 0.9), "不一致", "提案"),
        (_rep("claude", 0.51), "再計算一致", "確認済み"),
        (_rep("claude", 0.51) + _rep("muse", 0.40), "不一致", "反証"),
    ],
)
def test_record_axis_ignores_who_and_keeps_old_verdict(
    tmp_path, monkeypatch, replications, record, legacy
):
    themes, problems = _load_one(tmp_path, monkeypatch, CLAIM, replications)
    assert problems == []
    claim = themes[0].claims[0]
    assert claim.record == record
    assert claim.legacy_status == legacy
    # 数字と幅だけの主張から、結論（成功の判定）は作らない
    assert claim.conclusion == "未分類"


def test_new_records_by_others_do_not_revive_the_old_verdict(tmp_path, monkeypatch):
    themes, problems = _load_one(tmp_path, monkeypatch, CLAIM, _rep("muse", 0.40, "再実行"))
    assert problems == []
    claim = themes[0].claims[0]
    assert claim.record == "不一致"
    assert claim.legacy_status == "提案"
    assert claim.warning == ""


def test_old_counter_example_stays_as_a_warning_in_the_index(tmp_path, monkeypatch):
    themes, problems = _load_one(
        tmp_path, monkeypatch, CLAIM, _rep("claude", 0.51) + _rep("muse", 0.40)
    )
    assert problems == []
    assert themes[0].claims[0].warning == "旧判定で反証"
    text = claims.render_index(themes)
    assert "claude:旧記録○, muse:旧記録×" in text  # 記録は消さない
    assert "| 不一致 | claude:旧記録○, muse:旧記録× | 旧判定で反証 |" in text
    assert "1件（旧判定で反証 1）" in text
    assert "確認済み" not in text  # 旧判定を現行の集計に混ぜない


def _judged_theme(root: Path, line_value, *, with_result: bool = True, extra: str = "") -> None:
    """走らせる前の計画・結果ファイル・判定出力がそろった、1人で完結する主張。"""
    theme = root / "research" / "demo"
    (theme / "results" / "exp1").mkdir(parents=True)
    (theme / "notes").mkdir()
    (theme / "CARD.md").write_text(
        '+++\nid = "demo"\ntitle = "demo"\nquestion = "q"\nagents = ["claude-duet"]\n'
        'stage = "実験中"\nupdated = 2027-01-01\n+++\n',
        encoding="utf-8",
    )
    (theme / "notes" / "exp1_plan.md").write_text("L1: acc >= 0.4\n", encoding="utf-8")
    if with_result:
        (theme / "results" / "exp1" / "result.json").write_text(
            json.dumps(_record("claude-duet", 0.5)), encoding="utf-8"
        )
    (theme / "results" / "exp1_judged.json").write_text(
        json.dumps({"final": {"L1_good_enough": line_value}}), encoding="utf-8"
    )
    (theme / "claims.toml").write_text(
        '[[claim]]\nid = "C001"\nby = "claude-duet"\ndate = 2027-01-01\n'
        'statement = "s"\nmetric = "acc"\nvalue = 0.5\ntolerance = 0.05\n'
        'command = "python run.py {out}"\n'
        'result = "research/demo/results/exp1/result.json"\n'
        'plan = "research/demo/notes/exp1_plan.md"\n'
        'judged = "research/demo/results/exp1_judged.json"\n'
        'line = "final.L1_good_enough"\n' + extra,
        encoding="utf-8",
    )


def _load_judged(tmp_path, monkeypatch):
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    monkeypatch.setattr(claims, "RESEARCH", tmp_path / "research")
    monkeypatch.setattr(claims, "_git_head", lambda: "test")
    problems = claims.Problems()
    return claims.load_all(problems), problems


@pytest.mark.parametrize(
    ("line_value", "expected"),
    [(True, "基準達成"), (False, "未達"), (None, "保留"), ("保留", "保留")],
)
def test_conclusion_is_read_from_the_saved_judgement(tmp_path, monkeypatch, line_value, expected):
    _judged_theme(tmp_path, line_value)
    themes, problems = _load_judged(tmp_path, monkeypatch)
    assert problems == []
    claim = themes[0].claims[0]
    assert claim.conclusion == expected
    # 3つの軸は別々。結論が出ても、再計算や runtime への反映は推し量らない
    assert claim.record == "記録あり"
    assert themes[0].runtime == "不明"


def test_one_researcher_completes_a_claim_alone(tmp_path, monkeypatch, capsys):
    _judged_theme(tmp_path, True)
    _load_judged(tmp_path, monkeypatch)
    recount = tmp_path / "recount.json"
    recount.write_text(json.dumps(_record("claude-duet", 0.51)), encoding="utf-8")
    args = ["recompute", "demo/C001", "--agent", "claude-duet", "--result", str(recount)]
    assert claims.main(args) == 0
    themes, problems = _load_judged(tmp_path, monkeypatch)
    assert problems == []
    claim = themes[0].claims[0]
    assert (claim.conclusion, claim.record) == ("基準達成", "再計算一致")
    written = (tmp_path / "research" / "demo" / "replications.toml").read_text(encoding="utf-8")
    assert 'kind = "再計算"' in written
    assert 'commit = "test"' in written
    assert "at = " in written
    capsys.readouterr()
    assert claims.main(["show", "demo/C001"]) == 0
    shown = capsys.readouterr().out
    assert "実験の結論: 基準達成" in shown
    assert "記録と再計算: 再計算一致" in shown
    assert "製品コードへの反映（テーマ demo）: 不明" in shown
    assert "旧判定" in shown and "提案" in shown


def test_typed_value_is_recorded_but_is_not_a_match(tmp_path, monkeypatch):
    _judged_theme(tmp_path, False)
    _load_judged(tmp_path, monkeypatch)
    args = ["replicate", "demo/C001", "--agent", "claude-duet", "--value", "0.5"]
    assert claims.main(args) == 0  # 古い名前 replicate も使える
    themes, problems = _load_judged(tmp_path, monkeypatch)
    assert problems == []
    claim = themes[0].claims[0]
    assert (claim.conclusion, claim.record) == ("未達", "記録あり")
    assert claim.replications[0].kind == "手入力"


def test_explore_and_unsorted(tmp_path, monkeypatch):
    explore = CLAIM + "explore = true\n"
    plain = CLAIM.replace('id = "C001"', 'id = "C002"')
    themes, problems = _load_one(tmp_path, monkeypatch, explore + plain)
    assert problems == []
    assert [c.conclusion for c in themes[0].claims] == ["探索", "未分類"]
    text = claims.render_index(themes)
    assert "探索 1・未分類 1" in text


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: t.replace('line = "final.L1_good_enough"\n', ""), "3つ"),
        (lambda t: t.replace("final.L1_good_enough", "final.L9_missing"), "ありません"),
        (lambda t: t.replace("exp1_plan.md", "no_plan.md"), "plan"),
        (lambda t: t.replace("exp1_judged.json", "no_judged.json"), "judged"),
        (lambda t: t + "explore = true\n", "同時に"),
    ],
)
def test_incomplete_conclusion_is_reported(tmp_path, monkeypatch, change, message):
    _judged_theme(tmp_path, True)
    path = tmp_path / "research" / "demo" / "claims.toml"
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
    themes, problems = _load_judged(tmp_path, monkeypatch)
    assert any(message in item for item in problems), problems
    assert themes[0].claims == []


def test_conclusion_needs_a_recorded_number_and_a_yes_or_no(tmp_path, monkeypatch):
    _judged_theme(tmp_path, True, with_result=False)
    _, problems = _load_judged(tmp_path, monkeypatch)
    assert any("結果ファイル" in item for item in problems)
    _judged_theme(tmp_path / "second", 0.93)
    _, problems = _load_judged(tmp_path / "second", monkeypatch)
    assert any("true / false / null" in item for item in problems)


def test_own_result_outside_tolerance_is_a_mismatch(tmp_path, monkeypatch):
    _judged_theme(tmp_path, True)
    result = tmp_path / "research" / "demo" / "results" / "exp1" / "result.json"
    result.write_text(json.dumps(_record("claude-duet", 0.9)), encoding="utf-8")
    themes, problems = _load_judged(tmp_path, monkeypatch)
    assert problems == []
    assert themes[0].claims[0].record == "不一致"


@pytest.mark.parametrize(
    ("card_lines", "runtime", "message"),
    [
        ("", "不明", ""),
        ('runtime = "研究限定"\n', "研究限定", ""),
        ('runtime = "PR中"\n', "PR中", ""),
        ('runtime = "搭載済み"\n', "不明", "runtime は"),
        ('runtime = "mainで標準"\n', "mainで標準", "runtime_evidence"),
        ('runtime = "mainで任意"\nruntime_evidence = ["nowhere.py"]\n', "mainで任意", "nowhere.py"),
        ('runtime = "mainで任意"\nruntime_evidence = ["switch_test.py"]\n', "mainで任意", ""),
    ],
)
def test_runtime_axis_defaults_to_unknown_and_needs_evidence(
    tmp_path, monkeypatch, card_lines, runtime, message
):
    monkeypatch.setattr(claims, "RESEARCH", tmp_path)
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    (tmp_path / "switch_test.py").write_text("", encoding="utf-8")
    theme = _write_theme(tmp_path, CLAIM)
    card = theme / "CARD.md"
    card.write_text(
        card.read_text(encoding="utf-8").replace("updated =", card_lines + "updated ="),
        encoding="utf-8",
    )
    problems = claims.Problems()
    themes = claims.load_all(problems)
    assert themes[0].runtime == runtime
    if message:
        assert any(message in item for item in problems), problems
    else:
        assert problems == []


def test_repository_index_reports_the_three_axes_separately():
    problems = claims.Problems()
    text = claims.render_index(claims.load_all(problems))
    assert "| 実験の結論 | 記録と再計算 | 製品コードへの反映 |" in text
    assert "確かさ" not in text


def test_bad_claims_are_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(claims, "RESEARCH", tmp_path)
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    duplicate = CLAIM + CLAIM
    stranger = CLAIM.replace('id = "C001"', 'id = "C002"').replace('"codex"', '"someone"')
    bad_rep = '[[replication]]\nclaim = "C001"\nby = "claude"\nvalue = "x"\n'
    _write_theme(tmp_path, duplicate + stranger, bad_rep)
    problems = claims.Problems()
    claims.load_all(problems)
    text = "\n".join(problems)
    assert "重複" in text
    assert "登録外" in text
    assert "数値" in text


def test_result_record_rules():
    good = {
        "schema": "sparkbrain-result/1",
        "theme": "demo-theme",
        "agent": "claude-duet",
        "command": "python run.py",
        "commit": "abc",
        "seeds": [0, 1],
        "metrics": {"accuracy_clean": 0.5},
        "raw": ["research/demo-theme/results/raw.jsonl.gz"],
    }
    assert claims.result_problems(good) == []
    assert claims.result_problems({**good, "raw": []})
    assert claims.result_problems({**good, "metrics": {"a": float("nan")}})
    assert claims.result_problems({**good, "agent": "nobody"})
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "bench/schema/result.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(good, schema)


def _record(agent, value):
    return {
        "schema": "sparkbrain-result/1",
        "theme": "demo",
        "agent": agent,
        "command": "python run.py",
        "commit": "abc",
        "seeds": [0],
        "metrics": {"acc": value},
        "raw": ["raw.jsonl.gz"],
    }


def _sandbox(tmp_path, monkeypatch, command):
    theme = tmp_path / "research" / "demo"
    (theme / "results" / "C001").mkdir(parents=True)
    original = _record("claude", 0.5)
    (theme / "results" / "C001" / "result.json").write_text(json.dumps(original))
    (theme / "CARD.md").write_text(
        '+++\nid = "demo"\ntitle = "demo"\nquestion = "q"\nagents = ["claude"]\n'
        'stage = "実験中"\nupdated = 2026-12-17\n+++\n'
    )
    (theme / "claims.toml").write_text(
        '[[claim]]\nid = "C001"\nby = "claude"\ndate = 2026-12-17\n'
        'statement = "s"\nmetric = "acc"\nvalue = 0.5\ntolerance = 0.05\n'
        f"command = {json.dumps(command)}\n"
        'result = "research/demo/results/C001/result.json"\n'
    )
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    monkeypatch.setattr(claims, "RESEARCH", tmp_path / "research")
    monkeypatch.setattr(claims, "_git_head", lambda: "test")
    return theme, original


@pytest.mark.parametrize("bad", ["nan", "inf", "-inf"])
def test_replicate_rejects_non_finite_value(tmp_path, monkeypatch, bad):
    theme, _ = _sandbox(tmp_path, monkeypatch, "true {out}")
    with pytest.raises(SystemExit):
        claims.main(["replicate", "demo/C001", "--agent", "muse", "--value", bad])
    assert not (theme / "replications.toml").exists()


def test_replicate_run_keeps_original_result(tmp_path, monkeypatch):
    template = tmp_path / "replica.json"
    template.write_text(json.dumps(_record("muse", 0.52)))
    copier = (
        "import os, shutil, sys; os.makedirs(sys.argv[2], exist_ok=True); "
        "shutil.copy(sys.argv[1], os.path.join(sys.argv[2], 'result.json'))"
    )
    command = f'"{sys.executable}" -c "{copier}" "{template}" {{out}}'
    theme, original = _sandbox(tmp_path, monkeypatch, command)
    assert claims.main(["recompute", "demo/C001", "--agent", "muse", "--run"]) == 0
    kept = json.loads((theme / "results" / "C001" / "result.json").read_text())
    assert kept == original
    reps = list((theme / "results" / "replications").glob("C001-muse-*/result.json"))
    assert len(reps) == 1
    written = (theme / "replications.toml").read_text(encoding="utf-8")
    assert "value = 0.52" in written
    assert 'kind = "再実行"' in written


def test_claim_with_result_needs_out_placeholder(tmp_path, monkeypatch):
    _sandbox(tmp_path, monkeypatch, "python run.py --output research/demo/results/C001")
    problems = claims.Problems()
    claims.load_all(problems)
    assert any("{out}" in str(item) for item in problems)
