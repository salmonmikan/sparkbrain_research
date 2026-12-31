"""tools/overview.py（全体の今を 1 ページにまとめる、読むだけの道具）のテスト。"""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOW = dt.datetime(2027, 1, 1, 0, 0, tzinfo=dt.UTC)


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "sparkbrain_overview_tool", ROOT / "tools/overview.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


overview = _load_tool()
claims = overview._load_claims_tool()


def _pr(number, state="open", merged_at=None, draft=False, title="t"):
    return {
        "number": number,
        "title": title,
        "state": state,
        "draft": draft,
        "merged_at": merged_at,
        "closed_at": merged_at or ("2026-12-17T01:00:00Z" if state == "closed" else None),
        "updated_at": "2026-12-31T00:00:00Z",
    }


def _github(pulls, files=None, issues=None):
    return overview.GitHubState.from_json(
        {
            "fetched_at": "2027-01-01 09:00 JST",
            "pulls": pulls,
            "issues": issues or [],
            "files": files or {},
        }
    )


def _themes():
    problems = claims.Problems()
    return claims.load_all(problems)


def _render(github, switches="read", on_main=True, ref="main"):
    if switches == "read":
        switches = overview.runtime_switches(ROOT / overview.RUNTIME_MAIN)
    return overview.render(_themes(), github, NOW, "abc123", switches, on_main=on_main, ref=ref)


def test_runtime_switches_are_read_from_the_code_without_running_it():
    switches = {s.flag: s for s in overview.runtime_switches(ROOT / overview.RUNTIME_MAIN)}
    assert switches["--learn"].default == "none"
    assert "use" in switches["--learn"].choices
    assert switches["--view"].is_flag and switches["--view"].default is False
    assert switches["--birth"].default is None  # 指定しなければ、生まれない


def test_unreadable_runtime_code_is_unknown_not_empty(tmp_path):
    assert overview.runtime_switches(tmp_path / "nowhere.py") is None
    (tmp_path / "broken.py").write_text("def (:\n", encoding="utf-8")
    assert overview.runtime_switches(tmp_path / "broken.py") is None
    text = _render(overview.GitHubState(), switches=None)
    assert "runtime のコードを読めませんでした" in text


def test_card_line_that_calls_a_merged_pr_a_draft_is_reported():
    line = "- 履歴が要る課題が #210（下書き）で進行中。"
    merged = {210: _pr(210, "closed", merged_at="2026-12-16T16:54:00Z")}
    found = overview.stale_lines(line, merged)
    assert found == [(line, 210, "2026-12-17 にマージ済み")]  # 日本時間の日付
    assert overview.stale_lines(line, {210: _pr(210, "open", draft=True)}) == []
    assert overview.stale_lines(line, {}) == []  # 知らない番号（Issue など）は挙げない


def test_card_line_that_already_says_closed_is_not_reported():
    line = "- #203（下書き）は閉じた。評価のコードと結果がこのテーマに移ったため。"
    assert overview.stale_lines(line, {203: _pr(203, "closed")}) == []
    # 「下書き」が PR 番号から離れている行も挙げない（その PR の話とは限らない）
    far = "- 下書きの計画を書いた。そのあと実験を足し、結果は #207 にまとめた。"
    merged = {207: _pr(207, "closed", merged_at="2026-12-16T00:00:00Z")}
    assert overview.stale_lines(far, merged) == []


def test_card_line_that_says_merged_while_the_pr_is_not_is_reported():
    line = "- runtime に入れた（#373、マージ済み）。"
    assert overview.stale_lines(line, {373: _pr(373, "open", draft=True)})[0][2] == (
        "開いている（下書き）"
    )
    assert "マージせず終了" in overview.stale_lines(line, {373: _pr(373, "closed")})[0][2]
    merged = {373: _pr(373, "closed", merged_at="2026-12-31T00:00:00Z")}
    assert overview.stale_lines(line, merged) == []


def test_undecided_items_skip_nothing_and_keep_continuation_lines():
    body = (
        "## いまの要点\n\n- 要点\n\n## 未決（ゆうきさんに決めてほしいこと）\n\n"
        "- いまはなし。続きは聞かずに進める。\n- **採用するか。** bench の候補\n  2 行目\n\n"
        "本文の段落\n\n## ファイル\n\n- `code/run.py`\n"
    )
    assert overview.undecided(body) == ["**採用するか。** bench の候補 2 行目"]
    assert overview.undecided("## 未決\n\nなし。\n") == []
    assert overview.undecided("# 題\n\n- 未決の節がない\n") == []


def test_without_github_the_page_says_unknown_not_zero():
    text = _render(overview.GitHubState())
    assert "読んでいません" in text
    assert "食い違いは見つかりませんでした" not in text
    assert "開いている Issue はありません" not in text
    failed = overview.GitHubState(asked=True, error="URLError: <offline>")
    text = _render(failed)
    assert "**読めませんでした**" in text and "&lt;offline&gt;" in text
    assert "食い違いは見つかりませんでした" not in text


def test_open_pr_that_changes_the_runtime_is_not_shown_as_running_on_main():
    pulls = [_pr(373, "open", draft=True, title="runtime: grow | own"), _pr(999, "open")]
    files = {"373": ["src/sparkbrain/runtime/use.py"], "999": ["research/x/CARD.md"]}
    text = _render(_github(pulls, files))
    section = text.split("### まだ main に無いもの")[1].split("### 研究テーマとの対応")[0]
    assert "#373（下書き）" in section and "main にはまだ入っていません" in section
    assert "#999" not in section
    assert "grow \\| own" in section  # 題名の | は表を壊さない形にする
    table = text.split("## 何が動くか")[1].split("### まだ main に無いもの")[0]
    assert "`--learn`" in table and "grow" not in table


def test_page_lists_every_theme_and_never_infers_runtime_from_results():
    themes = _themes()
    text = _render(_github([]))
    for theme in themes:
        assert f"research/{theme.id}/CARD.md" in text
    unstated = [theme for theme in themes if "runtime" not in theme.card]
    assert f"カードに書かれていないテーマ {len(unstated)} 件は「不明」です" in text
    stated = text.split("### 研究テーマとの対応")[1].split("カードに書かれていないテーマ")[0]
    for theme in themes:
        shown = f"| {theme.id} | {theme.card.get('runtime')} |" in stated
        assert shown == ("runtime" in theme.card)
        assert "runtime" in theme.card or f"| {theme.id} |" not in stated
    assert "食い違いは見つかりませんでした" in text
    assert "対象のコミット: `abc123`（main）" in text
    assert "main の runtime では選べません" in text


def test_page_made_off_main_does_not_call_its_options_main(monkeypatch):
    text = _render(_github([]), on_main=False, ref="ブランチ someone/work")
    assert "対象のコミット: `abc123`（**main ではありません**: ブランチ someone/work）" in text
    section = text.split("## 何が動くか")[1].split("### まだ main に無いもの")[0]
    assert "main にまだ無いオプションが、下の表に混ざっていることがあります" in section
    assert "main の runtime では選べません" not in section
    unknown = _render(_github([]), on_main=None, ref="")
    assert "main かどうかは分かりません" in unknown
    assert "main の runtime では選べません" not in unknown

    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    assert overview.checkout_ref() == (True, "main")
    monkeypatch.setenv("GITHUB_REF", "refs/pull/406/merge")
    assert overview.checkout_ref() == (False, "PR #406 を main に取り込んだ場合のコード")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/someone/work")
    assert overview.checkout_ref() == (False, "ブランチ someone/work")


def test_fetch_failure_is_kept_as_a_failure(monkeypatch):
    def boom(url, token):
        raise OSError("no network")

    monkeypatch.setattr(overview, "_get", boom)
    state = overview.fetch_github("owner/name", None, NOW)
    assert state.asked and not state.ok and "no network" in state.error


def test_fetch_reads_pulls_issues_and_files_of_open_pulls(monkeypatch):
    def fake(url, token):
        if "/pulls?state=all" in url:
            return [_pr(1, "closed", merged_at="2026-12-01T00:00:00Z"), _pr(2, "open")]
        if "/issues?state=open" in url:
            return [
                {"number": 2, "title": "pr", "pull_request": {}},
                {"number": 3, "title": "課題", "updated_at": "2026-12-02T00:00:00Z"},
            ]
        if "/pulls/2/files" in url:
            return [{"filename": "src/sparkbrain/runtime/use.py"}]
        raise AssertionError(url)

    monkeypatch.setattr(overview, "_get", fake)
    state = overview.fetch_github("owner/name", None, NOW)
    assert state.ok and sorted(state.pulls) == [1, 2]
    assert [i["number"] for i in state.issues] == [3]
    assert state.files == {2: ["src/sparkbrain/runtime/use.py"]}
    again = overview.GitHubState.from_json(state.to_json())
    assert again.pulls == state.pulls and again.files == state.files
