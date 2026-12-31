#!/usr/bin/env python3
"""プロジェクト全体の今を 1 ページにまとめる。読むだけで、何も書き換えない。

    python tools/overview.py                     # リポジトリの中身だけから作る
    python tools/overview.py --fetch             # GitHub の PR・Issue の状態も読んで比べる
    python tools/overview.py --github-json g.json   # 保存しておいた GitHub の状態を使う
    python tools/overview.py --fetch --output overview.md

    python tools/overview.py --fetch --changelog draft.md   # 変更履歴の下書きも別に書き出す

何が分かるか:
    何を研究中か    研究カードと主張（research/）から
    何が動くか      runtime の起動オプション（src/sparkbrain/runtime/__main__.py）から
    版              pyproject.toml（正本）と、版を書いているほかの場所・タグ・リリース
    何が未解決か    カードの「未決」と、開いている Issue・PR。Issue をどのカードが挙げているか
    確かめてほしい記載   カードの本文と、GitHub の PR・Issue の今の状態が食い違う所
    変更履歴の下書き   CHANGELOG.md が最後に変わった後に main に入ったコミットを、場所で分けたもの

正本は、研究カード・主張・runtime のコード・GitHub の PR と Issue。このページは写しなので、
リポジトリには置かない（置くと古くなる）。研究する人が、このために書き足すものはない。

決めていること:
    - 日付が古いだけでは「古い」と言わない。研究の終了や方針は推し量らない。
    - GitHub の状態を読めなかったときは「読めなかった」と書く。「0 件」とは書かない。
    - runtime の一覧は、手元のコミットの runtime のコードからだけ作る。研究用のコードや
      研究の結果からは推し量らない。開いている PR は「まだ main に無いもの」に分ける。
    - 手元のコミットが main でないとき（作業ブランチ、PR）は、ページにそう書く。
      main にまだ無いオプションを「main で動く」とは書かない。
    - 版の番号、CHANGELOG.md、タグ、Issue は読むだけ。番号を上げるか、Issue を開くか閉じるかは
      決めない。変更履歴は「下書き」を出すだけで、CHANGELOG.md には書かない。

標準ライブラリだけで動く。
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import importlib.util
import json
import os
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_MAIN = Path("src/sparkbrain/runtime/__main__.py")
RUNTIME_DIR = "src/sparkbrain/runtime/"
API = "https://api.github.com"
JST = dt.timezone(dt.timedelta(hours=9), "JST")

# カードの本文で、PR 番号のそばにあれば「まだ開いている」と読める言葉・「入った」と読める言葉
OPEN_WORDS = (
    "下書き",
    "ドラフト",
    "進行中",
    "作業中",
    "準備中",
    "レビュー待ち",
    "マージ待ち",
    "未マージ",
    "draft",
    "wip",
)
DONE_WORDS = ("マージ済み", "マージした", "main に入った", "mainに入った", "main に入れた")
# 同じ所に「閉じた」などもあれば、カードはもう閉じたことを書いているので挙げない
CLOSED_WORDS = (*DONE_WORDS, "閉じ", "クローズ", "終了", "取り下げ", "置き換え")
NEAR = 14  # PR 番号の前後、何文字までを「そば」とみるか
NOTHING = re.compile(r"^(いまは|今は)?(なし|ない|ありません)")
PR_REF = re.compile(r"#(\d+)")
# 版の形をしたタグ（v0.3.1、0.4.0rc1 など）。archive/… のような記録用のタグは当たらない
VERSION_TAG = re.compile(r"v?\d+\.\d+(\.\d+)?([.\-+]?[0-9A-Za-z]+)*")
VERSION_IN_TEXT = re.compile(r"v?(\d+\.\d+(?:\.\d+)?(?:[.\-+]?[0-9A-Za-z]+)*)")
# 変更履歴の下書きで、コミットを分ける場所。上から順に当てはめ、最初に当たった所に入れる
AREAS = (
    ("runtime", "runtime（実際に動くもの）", ("src/sparkbrain/runtime",)),
    ("src", "そのほかの src/", ("src",)),
    ("bench", "物差し（bench/）", ("bench",)),
    (
        "rules",
        "決まり・道具・自動検査（AGENTS.md、tools/、.github/、pyproject.toml）",
        ("AGENTS.md", "tools", ".github", "pyproject.toml"),
    ),
)
MERGED_PR = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)")


def _load_claims_tool():
    """tools/claims.py を読み込む（-I で動かしても読めるよう、場所を指定して）。"""
    name = "sparkbrain_claims_tool"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("claims.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# ---------- runtime の起動オプション（main のコードから） ----------


@dataclass
class Switch:
    flag: str
    choices: tuple[str, ...]
    default: object
    is_flag: bool  # 値をとらないオン・オフのスイッチ
    help: str


def _literal(node: ast.AST | None) -> object:
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError):
        return ast.unparse(node)


def runtime_switches(path: Path) -> list[Switch] | None:
    """runtime の起動オプションを、コードを動かさずに読む。読めなければ None。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    switches = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_argument"
        ):
            continue
        flags = [f for f in (_literal(a) for a in node.args) if isinstance(f, str)]
        flags = [f for f in flags if f.startswith("--")]
        if not flags:
            continue
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        action = _literal(kw.get("action"))
        is_flag = action in ("store_true", "store_false")
        default = action == "store_false" if is_flag else _literal(kw.get("default"))
        choices = _literal(kw.get("choices"))
        switches.append(
            Switch(
                flag=flags[0],
                choices=tuple(str(c) for c in choices)
                if isinstance(choices, (tuple, list))
                else (),
                default=default,
                is_flag=is_flag,
                help=str(_literal(kw.get("help")) or ""),
            )
        )
    return switches


# ---------- GitHub の今の状態 ----------


@dataclass
class GitHubState:
    """PR と Issue の今の状態。ok が False なら、読めていない（0 件という意味ではない）。"""

    ok: bool = False
    asked: bool = False  # 読もうとしたか
    fetched_at: str = ""
    error: str = ""
    pulls: dict[int, dict] = field(default_factory=dict)
    issues: list[dict] = field(default_factory=list)
    files: dict[int, list[str]] = field(default_factory=dict)  # 開いている PR が変えるファイル
    files_missing: list[int] = field(default_factory=list)  # ファイルの一覧を読めなかった PR
    # ここから下は、読めなかったら None（「無い」という意味ではない）。理由は unread に残す
    closed_issues: dict[int, dict] | None = None  # 閉じた Issue
    tags: list[str] | None = None
    releases: list[dict] | None = None
    history: dict | None = None  # CHANGELOG.md が最後に変わった後の、main のコミット
    unread: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> dict:
        return {
            "fetched_at": self.fetched_at,
            "pulls": list(self.pulls.values()),
            "issues": self.issues,
            "files": {str(n): names for n, names in self.files.items()},
            "files_missing": self.files_missing,
            "closed_issues": None
            if self.closed_issues is None
            else list(self.closed_issues.values()),
            "tags": self.tags,
            "releases": self.releases,
            "history": self.history,
            "unread": self.unread,
        }

    @classmethod
    def from_json(cls, data: dict) -> GitHubState:
        return cls(
            ok=True,
            asked=True,
            fetched_at=str(data.get("fetched_at", "")),
            pulls={int(p["number"]): p for p in data.get("pulls", [])},
            issues=list(data.get("issues", [])),
            files={int(n): list(names) for n, names in data.get("files", {}).items()},
            files_missing=[int(n) for n in data.get("files_missing", [])],
            closed_issues=None
            if data.get("closed_issues") is None
            else {int(i["number"]): i for i in data["closed_issues"]},
            tags=None if data.get("tags") is None else [str(t) for t in data["tags"]],
            releases=None if data.get("releases") is None else list(data["releases"]),
            history=data.get("history"),
            unread={str(k): str(v) for k, v in (data.get("unread") or {}).items()},
        )

    def known_numbers(self) -> set[int] | None:
        """このリポジトリにある PR・Issue の番号。Issue を読み切れていなければ None。"""
        if not self.ok or self.closed_issues is None:
            return None
        return set(self.pulls) | {int(i["number"]) for i in self.issues} | set(self.closed_issues)


def _get(url: str, token: str | None) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "sparkbrain-overview",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as res:
        return json.load(res)


def _pages(url: str, token: str | None, limit: int = 30) -> list[dict]:
    items: list[dict] = []
    for page in range(1, limit + 1):
        batch = _get(f"{url}{'&' if '?' in url else '?'}per_page=100&page={page}", token)
        if not isinstance(batch, list):
            raise ValueError("一覧ではない答えが返りました")
        items.extend(batch)
        if len(batch) < 100:
            return items
    raise ValueError("件数が多すぎて、最後まで読めませんでした")


_FETCH_ERRORS = (urllib.error.URLError, OSError, ValueError, KeyError, TypeError, IndexError)


def fetch_history(repo: str, token: str | None) -> dict:
    """CHANGELOG.md が最後に変わったコミットより後に main に入ったコミットを、場所で分けて返す。

    手元の履歴は浅いことがあるので（Actions の checkout も浅い）、GitHub に尋ねる。
    「後に入った」は日付ではなく、つながり（そのコミットからは届かず、main からは届く）で決める。
    古い日付のコミットを持つブランチが後からマージされても、落とさないため。
    """
    base_url = f"{API}/repos/{repo}"
    newest = _get(f"{base_url}/commits?path=CHANGELOG.md&per_page=1", token)
    if not isinstance(newest, list) or not newest:
        raise ValueError("CHANGELOG.md を変えたコミットが見つかりません")
    base = newest[0]
    branch = str(_get(base_url, token)["default_branch"])

    def entry(commit: dict) -> dict:
        return {
            "sha": str(commit["sha"])[:9],
            "date": str(commit["commit"]["committer"]["date"]),
            "title": str(commit["commit"]["message"]).split("\n", 1)[0][:200],
            "area": "",
        }

    span = f"{base_url}/compare/{base['sha']}...{urllib.parse.quote(branch, safe='')}"
    commits: dict[str, dict] = {}
    for page in range(1, 31):
        answer = _get(f"{span}?per_page=100&page={page}", token)
        batch = answer["commits"]
        commits.update((str(c["sha"]), entry(c)) for c in batch)
        if len(commits) >= int(answer["total_commits"]) or not batch:
            break
    else:
        raise ValueError("件数が多すぎて、最後まで読めませんでした")
    if len(commits) != int(answer["total_commits"]):
        raise ValueError("main の履歴を最後まで読めませんでした")
    if commits:
        # 場所ごとの一覧は日付でしか絞れない。いちばん古い日付から読み、上の集まりと突き合わせる
        since = urllib.parse.quote(min(c["date"] for c in commits.values()))
        for key, _label, paths in AREAS:
            for path in paths:
                url = f"{base_url}/commits?since={since}&path={urllib.parse.quote(path)}"
                for commit in _pages(url, token):
                    found = commits.get(str(commit["sha"]))
                    if found is not None and not found["area"]:
                        found["area"] = key
    ordered = sorted(commits.values(), key=lambda c: c["date"], reverse=True)
    return {"base": entry(base), "commits": ordered}


def fetch_github(repo: str, token: str | None, now: dt.datetime) -> GitHubState:
    """PR（全部）と Issue を読む。失敗したら ok=False で理由を残す。

    タグ・リリース・main の履歴・閉じた Issue は、読めなくても全体は失敗にしない。
    読めなかったものは None のままにして、理由を unread に残す。
    """
    state = GitHubState(asked=True, fetched_at=_stamp(now))
    try:
        for pr in _pages(f"{API}/repos/{repo}/pulls?state=all", token):
            state.pulls[int(pr["number"])] = {
                "number": int(pr["number"]),
                "title": str(pr.get("title", "")),
                "state": str(pr.get("state", "")),
                "draft": bool(pr.get("draft")),
                "merged_at": pr.get("merged_at"),
                "closed_at": pr.get("closed_at"),
                "updated_at": pr.get("updated_at"),
            }
        for issue in _pages(f"{API}/repos/{repo}/issues?state=open", token):
            if "pull_request" in issue:  # この一覧には PR も混ざる
                continue
            state.issues.append(
                {
                    "number": int(issue["number"]),
                    "title": str(issue.get("title", "")),
                    "updated_at": issue.get("updated_at"),
                }
            )
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
        state.error = f"{type(exc).__name__}: {exc}"
        return state
    state.ok = True
    for number, pr in sorted(state.pulls.items()):
        if pr["state"] != "open":
            continue
        try:
            files = _pages(f"{API}/repos/{repo}/pulls/{number}/files", token)
            state.files[number] = [str(f.get("filename", "")) for f in files]
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
            state.files_missing.append(number)

    def closed_issues() -> dict[int, dict]:
        return {
            int(i["number"]): {
                "number": int(i["number"]),
                "title": str(i.get("title", "")),
                "closed_at": i.get("closed_at"),
            }
            for i in _pages(f"{API}/repos/{repo}/issues?state=closed", token)
            if "pull_request" not in i
        }

    def releases() -> list[dict]:
        return [
            {
                "tag": str(r.get("tag_name", "")),
                "draft": bool(r.get("draft")),
                "prerelease": bool(r.get("prerelease")),
                "published_at": r.get("published_at"),
            }
            for r in _pages(f"{API}/repos/{repo}/releases", token)
        ]

    extras = {
        "closed_issues": closed_issues,
        "tags": lambda: [str(t["name"]) for t in _pages(f"{API}/repos/{repo}/tags", token)],
        "releases": releases,
        "history": lambda: fetch_history(repo, token),
    }
    for name, read in extras.items():
        try:
            setattr(state, name, read())
        except _FETCH_ERRORS as exc:
            state.unread[name] = f"{type(exc).__name__}: {exc}"
    return state


def _repo_name() -> str | None:
    if os.environ.get("GITHUB_REPOSITORY"):
        return os.environ["GITHUB_REPOSITORY"]
    out = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    found = re.search(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?/?$", out)
    return found.group(1) if found else None


# ---------- カードの本文を読む ----------


def card_body(theme) -> str:
    claims = _load_claims_tool()
    text = (theme.path / "CARD.md").read_text(encoding="utf-8")
    return claims._front_matter(text)[1]


def undecided(body: str) -> list[str]:
    """カードの「未決」の節の項目。「なし」「いまはなし」で始まる項目は数えない。"""
    items: list[str] = []
    inside = False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line.startswith("## 未決")
            continue
        if not inside:
            continue
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif items and line.startswith((" ", "\t")) and line.strip():
            items[-1] += " " + line.strip()
    return [item for item in items if not NOTHING.match(item.replace("*", ""))]


def _pr_now(pr: dict) -> str:
    """PR の今の状態を、日本語で。"""
    if pr.get("merged_at"):
        return f"{_day(pr['merged_at'])} にマージ済み"
    if pr.get("state") == "closed":
        return f"{_day(pr.get('closed_at'))} にマージせず終了"
    return "開いている（下書き）" if pr.get("draft") else "開いている"


def stale_lines(body: str, pulls: dict[int, dict]) -> list[tuple[str, int, str]]:
    """本文の書き方と、PR の今の状態が食い違う行。(行, PR 番号, 今の状態) の組。

    PR 番号のすぐそばに「下書き」「進行中」などがあるのに PR が閉じている行と、
    「マージ済み」などがあるのに PR が main に入っていない行だけを挙げる。
    候補であって、断定ではない。
    「#203（下書き）は閉じた」のように、閉じたことも書いてある行は挙げない。
    """
    found = []
    for line in body.splitlines():
        for ref in PR_REF.finditer(line):
            pr = pulls.get(int(ref.group(1)))
            if pr is None:
                continue
            near = line[max(0, ref.start() - NEAR) : ref.end() + NEAR].lower()
            says_closed = any(word in near for word in CLOSED_WORDS)
            says_open = any(word in near for word in OPEN_WORDS) and not says_closed
            says_done = any(word in near for word in DONE_WORDS)
            is_open = pr.get("state") == "open"
            if (says_open and not is_open) or (says_done and not pr.get("merged_at")):
                found.append((line.strip(), int(ref.group(1)), _pr_now(pr)))
    return found


# ---------- 版（読むだけ） ----------


def versions() -> dict[str, str]:
    out = {}
    try:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        out["pyproject"] = str(project.get("project", {}).get("version", ""))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        out["pyproject"] = ""
    try:
        init = (ROOT / "src/sparkbrain/__init__.py").read_text(encoding="utf-8")
        found = re.search(r'^__version__\s*=\s*"([^"]*)"', init, re.MULTILINE)
        out["package"] = found.group(1) if found else ""
    except (OSError, UnicodeDecodeError):
        out["package"] = ""
    try:
        log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        found = re.search(r"^## +(.+)$", log, re.MULTILINE)
        out["changelog"] = found.group(1).strip() if found else ""
    except (OSError, UnicodeDecodeError):
        out["changelog"] = ""
    try:
        meta = json.loads((ROOT / "RELEASE_METADATA.json").read_text(encoding="utf-8"))
        out["metadata"] = str(meta.get("package_version", "")) if isinstance(meta, dict) else ""
    except (OSError, ValueError):
        out["metadata"] = ""
    try:
        contents = (ROOT / "PACKAGE_CONTENTS.md").read_text(encoding="utf-8")
        found = re.search(r"Package version:\s*`([^`]+)`", contents)
        out["contents"] = found.group(1) if found else ""
    except (OSError, UnicodeDecodeError):
        out["contents"] = ""
    return out


VERSION_PLACES = (
    ("pyproject", "`pyproject.toml`（正本）"),
    ("package", "`src/sparkbrain/__init__.py`"),
    ("metadata", "`RELEASE_METADATA.json`"),
    ("contents", "`PACKAGE_CONTENTS.md`"),
    ("changelog", "`CHANGELOG.md` の先頭"),
)


def _version_of(text: str) -> str:
    """「v0.3.2.dev0 — 2026-08-28」のような書き方から、版だけを取り出す。"""
    found = VERSION_IN_TEXT.search(text)
    return found.group(1) if found else ""


def version_mismatches(ver: dict[str, str]) -> list[str]:
    """正本（pyproject.toml）と違う版を書いている場所。

    読めなかった場所と、版を書いていない場所（「Unreleased」のような見出し）は数えない。
    """
    truth = _version_of(ver.get("pyproject", ""))
    if not truth:
        return []
    return [
        label
        for key, label in VERSION_PLACES[1:]
        if _version_of(ver.get(key, "")) not in ("", truth)  # 版の無い見出しは食い違いにしない
    ]


def version_section(ver: dict[str, str], github: GitHubState) -> list[str]:
    lines = ["", "## 版", "", "| 場所 | 書いてある版 |", "|---|---|"]
    for key, label in VERSION_PLACES:
        value = ver.get(key, "")
        lines.append(f"| {label} | {f'`{_cell(value)}`' if value else '読めませんでした'} |")
    wrong = version_mismatches(ver)
    lines.append("")
    if not ver.get("pyproject"):
        lines.append("- 食い違い: 不明（正本の `pyproject.toml` の版を読めませんでした）")
    elif wrong:
        lines.append(f"- 食い違い: **あります**。正本と違う版を書いている場所: {'・'.join(wrong)}")
    else:
        lines.append("- 食い違い: ありません（読めた場所はどれも正本と同じ版です）")
    truth = _version_of(ver.get("pyproject", ""))
    if not github.ok:
        lines.append("- タグとリリース: 不明（GitHub の状態を読んでいません）")
    else:
        if github.tags is None:
            why = _cell(github.unread.get("tags", ""), 100)
            lines.append(f"- タグ: **読めませんでした**（{why}）")
        else:
            shaped = [t for t in github.tags if VERSION_TAG.fullmatch(t)]
            shown = "・".join(f"`{_cell(t)}`" for t in shaped[:12]) + (
                f" ほか {len(shaped) - 12} 個" if len(shaped) > 12 else ""
            )
            lines.append(
                f"- タグ: {len(github.tags)} 個。版の形をしたタグ（`v1.2.3` など）: "
                + (shown if shaped else "ありません（どれも記録用の名前です）")
            )
            if truth:
                has = any(t.removeprefix("v") == truth for t in shaped)
                lines.append(
                    f"- 正本の版 `{truth}` に当たるタグ: {'あります' if has else 'ありません'}"
                )
        if github.releases is None:
            why = _cell(github.unread.get("releases", ""), 100)
            lines.append(f"- GitHub のリリース: **読めませんでした**（{why}）")
        else:
            lines.append(f"- GitHub のリリース: {len(github.releases)} 件")
    lines += [
        "",
        "版の番号を上げるか、タグを打つかは、この道具は決めません（読んで並べるだけです）。",
    ]
    return lines


# ---------- 課題の集約と、確かめてほしい記載 ----------


def issue_mentions(themes: list) -> dict[int, list[str]]:
    """「#番号」を、どのテーマのカードが挙げているか。"""
    found: dict[int, list[str]] = {}
    for theme in themes:
        for number in sorted({int(m.group(1)) for m in PR_REF.finditer(card_body(theme))}):
            found.setdefault(number, []).append(theme.id)
    return found


def candidates(themes: list, github: GitHubState) -> list[str] | None:
    """カードの記載と GitHub の今の状態が食い違う所（候補）。比べられなければ None。"""
    if not github.ok:
        return None
    known = github.known_numbers()
    closed = github.closed_issues or {}
    out: list[str] = []
    for theme in themes:
        body = card_body(theme)
        card = f"`research/{theme.id}/CARD.md`"
        for line, number, state in stale_lines(body, github.pulls):
            out.append(f"{card}: 「{_cell(line, 110)}」と書いていますが、#{number} は {state}です")
        for item in undecided(body):
            for number in sorted({int(m.group(1)) for m in PR_REF.finditer(item)}):
                if number in closed:
                    out.append(
                        f"{card}: 未決の項目「{_cell(item.replace('**', ''), 90)}」が挙げる "
                        f"Issue #{number} は、{_day(closed[number].get('closed_at'))} に"
                        "閉じています"
                    )
        if known is None:
            continue
        listed = [n for n in theme.card.get("prs", []) or [] if isinstance(n, int)]
        for number in listed:
            if number not in known:
                out.append(
                    f"{card}: `prs` の #{number} は、このリポジトリの PR にも Issue にもありません"
                )
            elif number not in github.pulls:
                out.append(f"{card}: `prs` の #{number} は、PR ではなく Issue です")
        newest = max(known, default=0)
        for number in sorted({int(m.group(1)) for m in PR_REF.finditer(body)}):
            if number > newest and number not in listed:
                out.append(f"{card}: 本文の #{number} は、このリポジトリにまだ無い番号です")
    return out


# ---------- 変更履歴の下書き ----------


def _commit_line(commit: dict) -> str:
    title = str(commit.get("title", ""))
    sha = "" if MERGED_PR.search(title) else f"（`{_cell(commit.get('sha', ''))}`）"
    return f"- {_day(commit.get('date'))} {_cell(title, 130)}{sha}"


def changelog_draft(github: GitHubState, heading: str = "## 変更履歴の下書き", full: bool = False):
    """CHANGELOG.md の最後の更新より後に main に入ったコミットを、場所で分けて並べる。

    full でなければ、数と runtime の一覧だけ（全体のページ用）。下書きで、何も書き換えない。
    """
    lines = ["", heading, ""]
    if not github.ok:
        why = "読めませんでした" if github.asked else "読んでいません"
        lines.append(f"不明（GitHub の状態を{why}）。")
        return lines
    if github.history is None:
        why = _cell(github.unread.get("history", ""), 120)
        lines.append(f"**main の履歴を読めませんでした**（{why}）。0 件という意味ではありません。")
        return lines
    base = github.history.get("base") or {}
    commits = list(github.history.get("commits") or [])
    lines += [
        f"`CHANGELOG.md` が最後に変わったコミット（`{_cell(base.get('sha', '?'))}`、"
        f"{_day(base.get('date'))}、「{_cell(base.get('title', ''), 70)}」）より後に main に入った"
        f"コミットは {len(commits)} 件です。変えた場所で分けました。",
        "",
        "**下書きです。** `CHANGELOG.md` も版の番号も、この道具は書き換えません。"
        "どれを変更履歴に書くか、いつ版を上げるかは、ここでは決めません。",
    ]
    for key, label, _paths in AREAS:
        mine = [c for c in commits if c.get("area") == key]
        lines += ["", f"### {label}: {len(mine)} 件", ""]
        if not mine:
            lines.append("ありません。")
        elif full or key == "runtime":
            lines += [_commit_line(c) for c in mine]
        else:
            lines.append(
                "一覧は、変更履歴の下書きのファイルにあります（`--changelog <ファイル>`）。"
            )
    rest = [c for c in commits if not c.get("area")]
    lines += [
        "",
        f"### 研究・記録など（上のどれも変えていないコミット）: {len(rest)} 件",
        "",
        "一覧は省きます。研究の中身は `research/INDEX.md` と各テーマのカードにあります。",
    ]
    return lines


# ---------- ページを作る ----------


def _stamp(now: dt.datetime) -> str:
    return now.astimezone(JST).strftime("%Y-%m-%d %H:%M JST")


def _day(value: object) -> str:
    """GitHub の時刻（UTC）を、日本時間の日付に。"""
    try:
        when = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return "日付不明"
    return when.astimezone(JST).date().isoformat()


def _cell(text: object, limit: int = 0) -> str:
    """表のますや箇条書きに入れてよい形にする（他の人が書いた題名も入るので）。"""
    out = " ".join(str(text).split())
    if limit and len(out) > limit:
        out = out[: limit - 1] + "…"
    return out.replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def _git_head() -> str:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    return _load_claims_tool()._git_head()


def checkout_ref() -> tuple[bool | None, str]:
    """手元のコミットが main かどうかと、その呼び名。分からなければ (None, "")。"""
    ref = os.environ.get("GITHUB_REF", "")
    if not ref:
        out = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        name = out.stdout.strip()
        if out.returncode != 0 or name in ("", "HEAD"):
            return None, ""
        ref = f"refs/heads/{name}"
    if ref == "refs/heads/main":
        return True, "main"
    if match := re.fullmatch(r"refs/pull/(\d+)/merge", ref):
        return False, f"PR #{match[1]} を main に取り込んだ場合のコード"
    return False, "ブランチ " + ref.removeprefix("refs/heads/")


def _default_text(switch: Switch) -> str:
    if switch.is_flag:
        return "オン" if switch.default else "オフ"
    if switch.default is None:
        return "指定なし"
    return f"`{switch.default}`"


def render(
    themes: list,
    github: GitHubState,
    now: dt.datetime,
    head: str,
    switches: list[Switch] | None,
    problems: list[str] | None = None,
    link_base: str = "",
    on_main: bool | None = None,
    ref: str = "",
) -> str:
    """link_base は、テーマへのリンクの頭（例: https://github.com/<owner>/<name>/blob/<sha>/）。

    on_main と ref は checkout_ref() の答え。main でないコミットの runtime を
    「main で動く」と書かないために使う。
    """
    if on_main:
        where = "main"
    elif on_main is None:
        where = "main かどうかは分かりません"
    else:
        where = f"**main ではありません**: {_cell(ref, 80)}"
    claims = _load_claims_tool()
    lines = [
        "# SparkBrain の今",
        "",
        "`python tools/overview.py` が、その場で作った写しです。正本は研究カード・主張・runtime の"
        "コード・GitHub の PR と Issue で、このページを直しても何も変わりません。",
        "",
        f"- 対象のコミット: `{head}`（{where}）",
        f"- 作った時刻: {_stamp(now)}",
    ]
    if github.ok:
        lines.append(f"- GitHub の PR・Issue の状態: {github.fetched_at} に読んだもの")
    elif github.asked:
        lines.append(
            "- GitHub の PR・Issue の状態: **読めませんでした**（"
            f"{_cell(github.error, 120)}）。下の GitHub に関わる欄は空ではなく「不明」です"
        )
    else:
        lines.append(
            "- GitHub の PR・Issue の状態: 読んでいません（`--fetch` を付けると読みます）。"
            "下の GitHub に関わる欄は空ではなく「不明」です"
        )
    ver = versions()
    wrong = version_mismatches(ver)
    lines.append(
        f"- パッケージの版: `{_cell(ver['pyproject']) or '不明'}`"
        + ("（**版の書き方に食い違いがあります**。下の「版」に）" if wrong else "")
        + f"。変更履歴の先頭: {_cell(ver['changelog']) or '不明'}"
    )
    for name, why in sorted(github.unread.items()):
        lines.append(f"- GitHub から **読めなかったもの**: {_cell(name)}（{_cell(why, 100)}）")
    if problems:
        lines.append(
            f"- 研究カード・主張の形式に直す所が {len(problems)} 件あります"
            "（`python tools/claims.py check` で見られます）"
        )

    # --- 何を研究中か
    all_claims = [c for t in themes for c in t.claims]
    stages = [t.card.get("stage", "?") for t in themes]
    order = {name: i for i, name in enumerate(claims.STAGES)}
    by_stage = sorted(
        themes,
        key=lambda t: (
            order.get(t.card.get("stage"), 99),
            -_ordinal(t.card.get("updated")),
            t.id,
        ),
    )
    doubts = candidates(by_stage, github)
    lines.append(
        "- 見てほしい所: 確かめてほしい記載 "
        + ("不明（GitHub の状態を読んでいません）" if doubts is None else f"{len(doubts)} 件")
        + f"、版の食い違い {'あり' if wrong else 'なし'}"
    )
    lines += [
        "",
        "## 何を研究中か",
        "",
        f"テーマ {len(themes)} 件（{claims._tally(stages, claims.STAGES)}）、"
        f"主張 {len(all_claims)} 件。",
        "",
        f"- 実験の結論: {claims._tally([c.conclusion for c in all_claims], claims.CONCLUSIONS)}",
        f"- 記録と再計算: {claims._tally([c.record for c in all_claims], claims.RECORDS)}",
        "",
        "| テーマ | 段階 | 問い | 主張 | カードの最終更新 |",
        "|---|---|---|---|---|",
    ]
    for theme in by_stage:
        lines.append(
            f"| [{theme.id}]({link_base}research/{theme.id}/CARD.md) "
            f"| {_cell(theme.card.get('stage', '?'))} "
            f"| {_cell(theme.card.get('question', ''), 70)} | {len(theme.claims)} "
            f"| {claims._date_text(theme.card.get('updated', '?'))} |"
        )

    # --- 何が動くか
    lines += [
        "",
        "## 何が動くか（runtime の起動オプション）",
        "",
    ]
    if on_main:
        lines.append(
            f"`{RUNTIME_MAIN}` の起動オプションを、main のこのコミットのコードから読んだものです。"
            "ここに無いものは、main の runtime では選べません。"
        )
    else:
        lines.append(
            f"`{RUNTIME_MAIN}` の起動オプションを、このコミットのコードから読んだものです。"
            f"**このコミットは main とは限りません（{where.replace('**', '')}）。"
            "main にまだ無いオプションが、下の表に混ざっていることがあります。**"
        )
    lines.append("")
    if switches is None:
        lines.append("**runtime のコードを読めませんでした。** 動くものは「不明」です。")
    else:
        lines += [
            "| スイッチ | 選べる値 | 何も指定しないとき | コードの説明 |",
            "|---|---|---|---|",
        ]
        for switch in switches:
            choices = " / ".join(f"`{c}`" for c in switch.choices)
            lines.append(
                f"| `{switch.flag}` | {choices or ('—' if switch.is_flag else '値')} "
                f"| {_default_text(switch)} | {_cell(switch.help) or '—'} |"
            )
        lines += [
            "",
            "「何も指定しないとき」はコードの `default` です。「指定なし」のスイッチは、"
            "ほかのスイッチとの組み合わせで値が決まります"
            "（決まり方は `python -m sparkbrain.runtime --help`）。",
        ]

    lines += ["", "### まだ main に無いもの（開いている PR）", ""]
    if not github.ok:
        lines.append("不明（GitHub の状態を読んでいません）。")
    else:
        touching = [
            n
            for n, names in sorted(github.files.items())
            if any(name.startswith(RUNTIME_DIR) for name in names)
        ]
        for number in touching:
            pr = github.pulls[number]
            draft = "下書き" if pr.get("draft") else "開いている"
            lines.append(
                f"- #{number}（{draft}）: {_cell(pr.get('title', ''), 90)} — "
                "runtime のコードを変える PR。**main にはまだ入っていません**"
            )
        if not touching:
            lines.append("runtime のコードを変える、開いている PR はありません。")
        if github.files_missing:
            missing = "・".join(f"#{n}" for n in github.files_missing)
            lines.append(f"- 変えるファイルを読めなかった PR: {missing}（不明）")

    declared = [t for t in themes if t.runtime != claims.RUNTIME_UNKNOWN]
    lines += ["", "### 研究テーマとの対応", ""]
    if declared:
        lines += ["| テーマ | 製品コードへの反映 | 根拠 |", "|---|---|---|"]
        for theme in declared:
            evidence = "・".join(f"`{e}`" for e in theme.card.get("runtime_evidence", []) or [])
            lines.append(f"| {theme.id} | {theme.runtime} | {evidence or '—'} |")
        lines.append("")
    lines.append(
        f"カードに書かれていないテーマ {len(themes) - len(declared)} 件は「不明」です"
        "（研究の結果から「入っている」とは推し量りません）。"
    )

    lines += version_section(ver, github)

    # --- 何が未解決か
    open_items = [(t, undecided(card_body(t))) for t in by_stage]
    open_items = [(t, items) for t, items in open_items if items]
    open_prs = [p for _, p in sorted(github.pulls.items()) if p["state"] == "open"]
    lines += [
        "",
        "## 何が未解決か",
        "",
        f"カードの未決 {sum(len(items) for _, items in open_items)} 件"
        f"（{len(open_items)} テーマ）、"
        + (
            f"開いている Issue {len(github.issues)} 件、開いている PR {len(open_prs)} 件。"
            if github.ok
            else "開いている Issue と PR は不明。"
        ),
        "",
        "### カードの「未決」",
        "",
    ]
    if open_items:
        for theme, items in open_items:
            lines.append(f"- **{theme.id}**（{_cell(theme.card.get('stage', '?'))}）")
            lines += [f"  - {_cell(item.replace('**', ''), 160)}" for item in items]
    else:
        lines.append("どのカードにも、未決の項目はありません。")
    lines += ["", "### 開いている Issue と PR", ""]
    if not github.ok:
        lines.append("不明（GitHub の状態を読んでいません）。")
    else:
        mentions = issue_mentions(by_stage)
        for issue in sorted(github.issues, key=lambda i: i["number"]):
            cards = "・".join(mentions.get(int(issue["number"]), []))
            lines.append(
                f"- Issue #{issue['number']}: {_cell(issue['title'], 90)}"
                f"（最終更新 {_day(issue.get('updated_at'))}。"
                + (f"挙げているカード: {cards}" if cards else "どのカードも挙げていません")
                + "）"
            )
        if not github.issues:
            lines.append("- 開いている Issue はありません。")
        for pr in open_prs:
            draft = "、下書き" if pr.get("draft") else ""
            lines.append(
                f"- PR #{pr['number']}: {_cell(pr['title'], 90)}"
                f"（最終更新 {_day(pr.get('updated_at'))}{draft}）"
            )
        if not open_prs:
            lines.append("- 開いている PR はありません。")

    # --- 確かめてほしい記載
    lines += ["", "## 確かめてほしい記載（候補）", ""]
    if doubts is None:
        lines.append("不明（GitHub の状態を読んでいないので、比べていません）。")
    else:
        lines += [f"- {doubt}" for doubt in doubts]
        if not doubts:
            lines.append("カードの記載と GitHub の状態に、食い違いは見つかりませんでした。")
        lines += [
            "",
            "比べたのは次の所だけです: PR 番号のそばに「下書き」「進行中」「マージ済み」などが"
            "ある行とその PR の今の状態、未決の項目が挙げる Issue が閉じていないか、"
            "カードの `prs` と本文の番号がこのリポジトリにあるか。日付が古いだけの行は挙げません。"
            "研究が終わったかどうかは推し量りません。",
        ]
        if github.closed_issues is None:
            lines.append(
                "閉じた Issue の一覧を読めなかったので、Issue と番号については比べていません。"
            )
    lines += changelog_draft(github)
    return "\n".join(lines) + "\n"


def _ordinal(value: object) -> int:
    return value.toordinal() if isinstance(value, dt.date) else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "--fetch", action="store_true", help="GitHub の PR・Issue・タグ・main の履歴を読む"
    )
    ap.add_argument("--github-json", type=Path, help="保存しておいた GitHub の状態を使う")
    ap.add_argument("--save-github", type=Path, help="読んだ GitHub の状態を保存する")
    ap.add_argument("--repo", help="owner/name。省くと GITHUB_REPOSITORY か origin から決める")
    ap.add_argument("--output", type=Path, help="書き出す先。省くと画面に出す")
    ap.add_argument("--changelog", type=Path, help="変更履歴の下書き（全部の一覧）を書き出す先")
    args = ap.parse_args(argv)

    now = dt.datetime.now(dt.UTC)
    github = GitHubState()
    if args.github_json:
        try:
            github = GitHubState.from_json(json.loads(args.github_json.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            github = GitHubState(asked=True, error=f"{type(exc).__name__}: {exc}")
    elif args.fetch:
        if repo := args.repo or _repo_name():
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            github = fetch_github(repo, token, now)
        else:
            github = GitHubState(asked=True, error="リポジトリの名前が分かりません（--repo）")
    if args.save_github and github.ok:
        args.save_github.write_text(
            json.dumps(github.to_json(), ensure_ascii=False, indent=1), encoding="utf-8"
        )

    claims = _load_claims_tool()
    problems = claims.Problems()
    themes = claims.load_all(problems)
    repo = args.repo or _repo_name()
    sha = os.environ.get("GITHUB_SHA", "")
    on_main, ref = checkout_ref()
    text = render(
        themes,
        github,
        now,
        _git_head(),
        runtime_switches(ROOT / RUNTIME_MAIN),
        list(problems),
        link_base=f"https://github.com/{repo}/blob/{sha}/" if repo and sha else "",
        on_main=on_main,
        ref=ref,
    )
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if args.changelog:
        draft = changelog_draft(github, heading="# 変更履歴の下書き", full=True)
        draft.insert(3, f"main の履歴を GitHub から読んだ時刻: {github.fetched_at or '不明'}\n")
        args.changelog.write_text("\n".join(draft).lstrip("\n") + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
