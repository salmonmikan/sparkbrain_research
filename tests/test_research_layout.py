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


def _rep(by: str, value: float) -> str:
    return f'[[replication]]\nclaim = "C001"\nby = "{by}"\ndate = 2026-12-17\nvalue = {value}\n'


@pytest.mark.parametrize(
    ("replications", "expected"),
    [
        ("", "提案"),
        (_rep("codex", 0.9), "提案"),  # 本人の追試は数えない
        (_rep("claude", 0.51), "確認済み"),
        (_rep("claude", 0.51) + _rep("muse", 0.40), "反証"),
    ],
)
def test_claim_status_is_decided_by_numbers(tmp_path, monkeypatch, replications, expected):
    monkeypatch.setattr(claims, "RESEARCH", tmp_path)
    monkeypatch.setattr(claims, "ROOT", tmp_path)
    _write_theme(tmp_path, CLAIM, replications)
    problems = claims.Problems()
    themes = claims.load_all(problems)
    assert problems == []
    assert themes[0].claims[0].status == expected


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
    assert claims.main(["replicate", "demo/C001", "--agent", "muse", "--run"]) == 0
    kept = json.loads((theme / "results" / "C001" / "result.json").read_text())
    assert kept == original
    reps = list((theme / "results" / "replications").glob("C001-muse-*/result.json"))
    assert len(reps) == 1
    assert "value = 0.52" in (theme / "replications.toml").read_text()


def test_claim_with_result_needs_out_placeholder(tmp_path, monkeypatch):
    _sandbox(tmp_path, monkeypatch, "python run.py --output research/demo/results/C001")
    problems = claims.Problems()
    claims.load_all(problems)
    assert any("{out}" in str(item) for item in problems)
