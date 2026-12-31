#!/usr/bin/env python3
"""プロジェクト全体の今を 1 ページにまとめる。読むだけで、何も書き換えない。

    python tools/overview.py                     # リポジトリの中身だけから作る
    python tools/overview.py --fetch             # GitHub の PR・Issue の状態も読んで比べる
    python tools/overview.py --github-json g.json   # 保存しておいた GitHub の状態を使う
    python tools/overview.py --fetch --output overview.md

何が分かるか:
    何を研究中か    研究カードと主張（research/）から
    何が動くか      runtime の起動オプション（src/sparkbrain/runtime/__main__.py）から
    何が未解決か    カードの「未決」と、開いている Issue・PR から
    確かめてほしい記載   カードの本文と、GitHub の PR の今の状態が食い違う所

正本は、研究カード・主張・runtime のコード・GitHub の PR と Issue。このページは写しなので、
リポジトリには置かない（置くと古くなる）。研究する人が、このために書き足すものはない。

決めていること:
    - 日付が古いだけでは「古い」と言わない。研究の終了や方針は推し量らない。
    - GitHub の状態を読めなかったときは「読めなかった」と書く。「0 件」とは書かない。
    - runtime の一覧は、手元のコミットの runtime のコードからだけ作る。研究用のコードや
      研究の結果からは推し量らない。開いている PR は「まだ main に無いもの」に分ける。
    - 手元のコミットが main でないとき（作業ブランチ、PR）は、ページにそう書く。
      main にまだ無いオプションを「main で動く」とは書かない。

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

    def to_json(self) -> dict:
        return {
            "fetched_at": self.fetched_at,
            "pulls": list(self.pulls.values()),
            "issues": self.issues,
            "files": {str(n): names for n, names in self.files.items()},
            "files_missing": self.files_missing,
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
        )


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


def fetch_github(repo: str, token: str | None, now: dt.datetime) -> GitHubState:
    """PR（全部）と開いている Issue を読む。失敗したら ok=False で理由を残す。"""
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
    return out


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
    lines.append(
        f"- パッケージの版: pyproject `{ver['pyproject'] or '不明'}`・実装 "
        f"`{ver['package'] or '不明'}`"
        + ("" if ver["pyproject"] == ver["package"] else "（**食い違っています**）")
        + f"。変更履歴の先頭: {_cell(ver['changelog']) or '不明'}"
    )
    if problems:
        lines.append(
            f"- 研究カード・主張の形式に直す所が {len(problems)} 件あります"
            "（`python tools/claims.py check` で見られます）"
        )

    # --- 何を研究中か
    all_claims = [c for t in themes for c in t.claims]
    stages = [t.card.get("stage", "?") for t in themes]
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
    order = {name: i for i, name in enumerate(claims.STAGES)}
    by_stage = sorted(
        themes,
        key=lambda t: (
            order.get(t.card.get("stage"), 99),
            -_ordinal(t.card.get("updated")),
            t.id,
        ),
    )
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

    # --- 何が未解決か
    lines += ["", "## 何が未解決か", "", "### カードの「未決」", ""]
    open_items = [(t, undecided(card_body(t))) for t in by_stage]
    open_items = [(t, items) for t, items in open_items if items]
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
        for issue in sorted(github.issues, key=lambda i: i["number"]):
            lines.append(
                f"- Issue #{issue['number']}: {_cell(issue['title'], 90)}"
                f"（最終更新 {_day(issue.get('updated_at'))}）"
            )
        if not github.issues:
            lines.append("- 開いている Issue はありません。")
        open_prs = [p for _, p in sorted(github.pulls.items()) if p["state"] == "open"]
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
    if not github.ok:
        lines.append("不明（GitHub の状態を読んでいないので、比べていません）。")
    else:
        count = 0
        for theme in by_stage:
            for line, number, state in stale_lines(card_body(theme), github.pulls):
                count += 1
                lines.append(
                    f"- `research/{theme.id}/CARD.md`: 「{_cell(line, 110)}」と書いていますが、"
                    f"#{number} は {state}です"
                )
        if not count:
            lines.append("カードの本文と PR の状態に、食い違いは見つかりませんでした。")
        lines += [
            "",
            "PR 番号のそばに「下書き」「進行中」「マージ済み」などがある行を、PR の今の状態と比べた"
            "だけです。日付が古いだけの行は挙げません。研究が終わったかどうかは推し量りません。",
        ]
    return "\n".join(lines) + "\n"


def _ordinal(value: object) -> int:
    return value.toordinal() if isinstance(value, dt.date) else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="GitHub の PR・Issue の状態を読む")
    ap.add_argument("--github-json", type=Path, help="保存しておいた GitHub の状態を使う")
    ap.add_argument("--save-github", type=Path, help="読んだ GitHub の状態を保存する")
    ap.add_argument("--repo", help="owner/name。省くと GITHUB_REPOSITORY か origin から決める")
    ap.add_argument("--output", type=Path, help="書き出す先。省くと画面に出す")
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
