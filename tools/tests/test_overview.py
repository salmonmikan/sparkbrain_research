"""tools/overview.py（全体の今を 1 ページにまとめる、読むだけの道具）のテスト。"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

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
        if "/issues?state=closed" in url:
            return [
                {"number": 1, "title": "pr", "pull_request": {}},
                {"number": 4, "title": "済んだ課題", "closed_at": "2026-12-03T00:00:00Z"},
            ]
        if "/tags" in url:
            return [{"name": "archive/old"}, {"name": "v0.3.1"}]
        if "/releases" in url:
            return []
        if "/commits?path=CHANGELOG.md" in url:
            return [_commit("base000000", "feat: 前の版", "2026-08-28T14:08:22Z")]
        if "/compare/base000000...main" in url:
            return {"total_commits": 0, "commits": []}
        if url.endswith("/repos/owner/name"):
            return {"default_branch": "main"}
        raise AssertionError(url)

    monkeypatch.setattr(overview, "_get", fake)
    state = overview.fetch_github("owner/name", None, NOW)
    assert state.ok and sorted(state.pulls) == [1, 2]
    assert [i["number"] for i in state.issues] == [3]
    assert state.files == {2: ["src/sparkbrain/runtime/use.py"]}
    assert sorted(state.closed_issues) == [4] and state.tags == ["archive/old", "v0.3.1"]
    assert state.releases == [] and state.history["commits"] == [] and state.unread == {}
    assert state.known_numbers() == {1, 2, 3, 4}
    again = overview.GitHubState.from_json(json.loads(json.dumps(state.to_json())))
    assert again.pulls == state.pulls and again.files == state.files
    assert again.closed_issues == state.closed_issues and again.tags == state.tags
    assert again.releases == [] and again.history == state.history


# ---------- 版・課題の集約・変更履歴の下書き ----------

VERSIONS = {
    "pyproject": "0.3.2.dev0",
    "package": "0.3.2.dev0",
    "metadata": "0.3.2.dev0",
    "contents": "0.3.2.dev0",
    "changelog": "v0.3.2.dev0 — 2026-08-28",
}


def _commit(sha, title, date="2026-12-01T00:00:00Z"):
    return {"sha": sha, "commit": {"committer": {"date": date}, "message": f"{title}\n\n本文"}}


def _theme(tmp_path, body, prs=()):
    folder = tmp_path / "some-theme"
    folder.mkdir()
    (folder / "CARD.md").write_text(f"+++\nid = 'some-theme'\n+++\n\n{body}", encoding="utf-8")
    return SimpleNamespace(id="some-theme", path=folder, card={"prs": list(prs)})


def test_versions_of_this_repository_agree_and_a_different_one_is_reported():
    assert overview.version_mismatches(overview.versions()) == []
    assert overview.version_mismatches(VERSIONS) == []
    wrong = overview.version_mismatches(VERSIONS | {"package": "0.4.0", "contents": "0.3.1"})
    assert wrong == ["`src/sparkbrain/__init__.py`", "`PACKAGE_CONTENTS.md`"]
    text = "\n".join(overview.version_section(VERSIONS | {"package": "0.4.0"}, _github([])))
    assert "食い違い: **あります**" in text and "`src/sparkbrain/__init__.py`" in text


def test_unreadable_version_is_unknown_not_a_mismatch():
    # 読めなかった場所と、版を書いていない見出しは「食い違い」にしない
    partly = VERSIONS | {"metadata": "", "changelog": "Unreleased"}
    assert overview.version_mismatches(partly) == []
    text = "\n".join(overview.version_section(partly, _github([])))
    assert "| `RELEASE_METADATA.json` | 読めませんでした |" in text
    # 正本を読めなければ、ほかが揃っていても「ありません」とは言わない
    text = "\n".join(overview.version_section(VERSIONS | {"pyproject": ""}, _github([])))
    assert "食い違い: 不明" in text and "食い違い: ありません" not in text


def test_tags_and_releases_that_were_not_read_are_not_shown_as_none():
    github = _github([])
    github.unread = {"tags": "ValueError: 多すぎ", "releases": "URLError: <offline>"}
    text = "\n".join(overview.version_section(VERSIONS, github))
    assert "タグ: **読めませんでした**" in text and "リリース: **読めませんでした**" in text
    assert "0 件" not in text and "ありません（どれも" not in text
    assert "GitHub から **読めなかったもの**" in _render(github)
    assert "タグとリリース: 不明" in "\n".join(
        overview.version_section(VERSIONS, overview.GitHubState())
    )

    github = _github([])
    github.tags = ["archive/v0.3.1-notes", "evidence/h7/2026-09-01", "v0.3.1", "0.4.0rc1"]
    github.releases = []
    text = "\n".join(overview.version_section(VERSIONS, github))
    assert "タグ: 4 個" in text and "`v0.3.1`・`0.4.0rc1`" in text and "archive" not in text
    assert "正本の版 `0.3.2.dev0` に当たるタグ: ありません" in text
    assert "GitHub のリリース: 0 件" in text
    github.tags.append("v0.3.2.dev0")
    assert "に当たるタグ: あります" in "\n".join(overview.version_section(VERSIONS, github))


def test_history_sorts_commits_by_the_first_area_they_touch(monkeypatch):
    base = _commit("base000000", "feat: 前の版", "2026-08-28T14:08:22Z")
    # 古い日付のコミット（前の版より前に書かれ、後からマージされたブランチのもの）も数える
    old = _commit("ddd4444444", "runtime: 古いブランチの変更", "2026-08-01T00:00:00Z")
    merged = [
        _commit("aaa1111111", "[x] runtime: 切り替えを足す (#12)", "2026-12-03T00:00:00Z"),
        _commit("bbb2222222", "ci: 検査を直す", "2026-12-02T00:00:00Z"),
        _commit("ccc3333333", "[x] theme: 実験 3 (#13)", "2026-12-01T00:00:00Z"),
        old,
    ]
    unrelated = _commit("eee5555555", "runtime: 前の版に入っている変更", "2026-08-10T00:00:00Z")
    by_path = {
        "src/sparkbrain/runtime": [merged[0], old, unrelated],
        "src": [merged[0], old],  # runtime を変えたコミットは src にも出るが、runtime に数える
        ".github": [merged[1]],
    }

    def fake(url, token):
        parts = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parts.query)
        if parts.path.endswith("/repos/owner/name"):
            return {"default_branch": "main"}
        if "/compare/" in parts.path:
            assert parts.path.endswith("/compare/base000000...main")
            page = int(query["page"][0])
            return {"total_commits": 4, "commits": merged[2 * page - 2 : 2 * page]}
        if "since" not in query:
            assert query["path"] == ["CHANGELOG.md"] and query["per_page"] == ["1"]
            return [base]
        assert query["since"] == ["2026-08-01T00:00:00Z"]  # 集まりの中でいちばん古い日付
        return by_path.get(query["path"][0], [])

    monkeypatch.setattr(overview, "_get", fake)
    history = overview.fetch_history("owner/name", None)
    assert history["base"]["sha"] == "base00000" and history["base"]["title"] == "feat: 前の版"
    assert [(c["sha"], c["area"]) for c in history["commits"]] == [
        ("aaa111111", "runtime"),
        ("bbb222222", "rules"),
        ("ccc333333", ""),
        ("ddd444444", "runtime"),
    ]


def test_history_that_stops_short_is_a_failure_not_a_shorter_list(monkeypatch):
    base = _commit("base000000", "feat: 前の版", "2026-08-28T14:08:22Z")

    def fake(url, token):
        if "/compare/" in url:
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["page"][0])
            return {
                "total_commits": 3,
                "commits": [_commit("aaa1111111", "t")] if page == 1 else [],
            }
        return [base] if "CHANGELOG.md" in url else {"default_branch": "main"}

    monkeypatch.setattr(overview, "_get", fake)
    try:
        overview.fetch_history("owner/name", None)
    except ValueError as exc:
        assert "最後まで読めませんでした" in str(exc)
    else:
        raise AssertionError("途中までの一覧を、全部として返した")


def test_changelog_draft_lists_runtime_and_only_counts_research():
    github = _github([])
    github.history = {
        "base": {"sha": "base00000", "date": "2026-08-28T14:08:22Z", "title": "feat: 前の版"},
        "commits": [
            {"sha": "aaa111111", "date": "2026-12-01T00:00:00Z", "title": "runtime: 足す (#12)"},
            {"sha": "bbb222222", "date": "2026-12-02T00:00:00Z", "title": "ci: 検査を直す"},
            {"sha": "ccc333333", "date": "2026-12-03T00:00:00Z", "title": "theme: 実験 3 (#13)"},
        ],
    }
    for commit, area in zip(github.history["commits"], ["runtime", "rules", ""], strict=True):
        commit["area"] = area
    short = "\n".join(overview.changelog_draft(github))
    assert "**下書きです。**" in short and "コミットは 3 件" in short
    assert "- 2026-12-01 runtime: 足す (#12)" in short  # PR 番号があればコミットの印は付けない
    assert "ci: 検査を直す" not in short and "決まり・道具・自動検査" in short
    assert "theme: 実験 3" not in short
    assert "研究・記録など（上のどれも変えていないコミット）: 1 件" in short
    full = "\n".join(overview.changelog_draft(github, full=True))
    assert "- 2026-12-02 ci: 検査を直す（`bbb222222`）" in full and "theme: 実験 3" not in full
    assert "## 変更履歴の下書き" in _render(github)
    again = overview.GitHubState.from_json(json.loads(json.dumps(github.to_json())))
    assert again.history == github.history and again.tags is None


def test_history_that_was_not_read_is_not_shown_as_no_changes():
    github = _github([])  # 前の形の保存（履歴の欄が無い）も読める
    assert github.ok and github.history is None and github.closed_issues is None
    github.unread = {"history": "ValueError: 件数が多すぎて、最後まで読めませんでした"}
    text = "\n".join(overview.changelog_draft(github))
    assert "**main の履歴を読めませんでした**" in text and "0 件という意味ではありません" in text
    assert "下書きです" not in text
    assert "不明（GitHub の状態を読んでいません）" in "\n".join(
        overview.changelog_draft(overview.GitHubState())
    )


def test_undecided_item_that_cites_a_closed_issue_is_reported(tmp_path):
    body = (
        "## いまの要点\n\n- #7 の続き。\n\n## 未決（ゆうきさんに決めてほしいこと）\n\n"
        "- **物差しに入れるか。** Issue #5 で相談中\n- 開いている #6 の件\n"
    )
    theme = _theme(tmp_path, body)
    github = _github([_pr(7)], issues=[{"number": 6, "title": "開いている課題"}])
    assert overview.candidates([theme], overview.GitHubState()) is None  # 比べられない
    assert overview.candidates([theme], github) == []  # 閉じた Issue を読めていない
    github.closed_issues = {
        5: {"number": 5, "title": "古い相談", "closed_at": "2026-12-20T00:00:00Z"}
    }
    found = overview.candidates([theme], github)
    assert len(found) == 1 and "Issue #5 は、2026-12-20 に閉じています" in found[0]
    assert "物差しに入れるか。" in found[0] and "**" not in found[0]
    assert overview.issue_mentions([theme]) == {
        5: ["some-theme"],
        6: ["some-theme"],
        7: ["some-theme"],
    }


def test_card_numbers_that_are_not_pull_requests_are_reported(tmp_path):
    theme = _theme(tmp_path, "## いまの要点\n\n- 次は #99 で出す。#3 は済み。\n", prs=[3, 4, 50])
    github = _github([_pr(3, "closed", merged_at="2026-12-01T00:00:00Z"), _pr(8)])
    github.closed_issues = {4: {"number": 4, "title": "課題", "closed_at": None}}
    found = overview.candidates([theme], github)
    assert [f.split(": ", 1)[1] for f in found] == [
        "`prs` の #4 は、PR ではなく Issue です",
        "`prs` の #50 は、このリポジトリの PR にも Issue にもありません",
        "本文の #99 は、このリポジトリにまだ無い番号です",
    ]


def test_open_issue_shows_which_cards_mention_it():
    themes = _themes()
    cited = sorted(overview.issue_mentions(themes))
    assert cited, "どのカードも番号を挙げていない"
    issues = [{"number": cited[0], "title": "挙げられた課題"}, {"number": 99999, "title": "孤立"}]
    text = _render(_github([], issues=issues))
    assert f"Issue #{cited[0]}: 挙げられた課題" in text and "挙げているカード: " in text
    assert "Issue #99999: 孤立" in text and "どのカードも挙げていません" in text


def test_fetch_keeps_what_it_could_read_when_an_extra_fails(monkeypatch):
    def fake(url, token):
        if "/pulls?state=all" in url or "/issues?state=open" in url:
            return []
        if "/tags" in url:
            return [{"name": "v0.1.0"}]
        raise OSError("no network")

    monkeypatch.setattr(overview, "_get", fake)
    state = overview.fetch_github("owner/name", None, NOW)
    assert state.ok and state.tags == ["v0.1.0"]
    assert state.releases is None and state.history is None and state.closed_issues is None
    assert sorted(state.unread) == ["closed_issues", "history", "releases"]
    assert state.known_numbers() is None


def test_changelog_file_is_a_draft_and_nothing_in_the_repository_is_written(tmp_path):
    saved = tmp_path / "github.json"
    saved.write_text(json.dumps(_github([]).to_json()), encoding="utf-8")
    before = {p: (ROOT / p).read_bytes() for p in ("CHANGELOG.md", "pyproject.toml")}
    out, draft = tmp_path / "page.md", tmp_path / "draft.md"
    args = ["--github-json", str(saved), "--output", str(out), "--changelog", str(draft)]
    assert overview.main(args) == 0
    assert draft.read_text(encoding="utf-8").startswith("# 変更履歴の下書き\n")
    assert "## 版" in out.read_text(encoding="utf-8")
    assert before == {p: (ROOT / p).read_bytes() for p in before}
