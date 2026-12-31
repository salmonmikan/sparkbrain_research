"""リポジトリの棚卸し：何がどこから使われているかを一覧にする道具（読み取りだけ）。

使い方（リポジトリ直下で）:
    python tools/inventory.py --out /tmp/inventory            # ブランチとファイルの両方
    python tools/inventory.py --only files --out /tmp/inventory   # ネットワークを使わない
    python tools/inventory.py --only branches --out /tmp/inventory

出力は `inventory.json`（機械で読む一覧）と `SUMMARY.md`（人が読む要約）の2つ。
`--out` はリポジトリの外のフォルダにする。省くと要約だけを表示する。
ブランチを調べるときは、PR の一覧を `gh api` で読む（なければ GITHUB_TOKEN か、認証なし）。

この道具は何も消さず、動かさず、名前も変えない。GitHub にも書き込まない。手元のコピーに足すのは、
リモートのブランチとタグを写した `refs/inventory/` だけ（自分のブランチやタグには触れない）。
ファイルの一覧は HEAD のもの、中身は作業フォルダのものを読むので、変更のない手元コピーで動かす。
判定は「片づけてよい」という許可ではなく、人が見るための材料。
参照が見つからないだけのファイルは「要調査」で止める。

ブランチの判定（4つ）:
    保持        既定ブランチ、保護つき、開いている PR の先頭か土台、main にない新しい作業
    整理候補    先端が main の履歴に入っている。
                または、main に入った PR の先頭のままで、中身も main に入っている
    差分あり    main にない作業が残っている、PR のあとにコミットが足された、
                旧一覧のコミットと違う、など
    情報不足    PR や保護の情報を取れなかった、履歴が浅い、など
                （取れなかったものを「候補なし」と数えない）

ファイルの判定（5つ）:
    保護            AGENTS.md が動かさないと決めている場所（archive/ scripts/ artifacts/ bench/）
    研究の記録      テーマのカード・主張・結果・メモ（うまくいかなかった結果も消さない）
    使用中          入口になるファイルか、現役のファイルから名指しで使われている
    記録からのみ参照  古い報告や結果の中でだけ名前が出てくる
    要調査          参照が見つからない（動的な読み込みや、手で打つコマンドは見落とすことがある）

標準ライブラリだけで動く（Python 3.11+）。
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import fnmatch
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sparkbrain-inventory/1"
OLD_LIST = "archive/BRANCHES.md"
OLD_TAG_PREFIX = "archive/branch/"
MIRROR = "refs/inventory"
RECENT_DAYS = 14  # main にない作業がこれより新しければ「進行中かもしれない」として保持

KEEP, TIDY, DIFF, UNKNOWN = "保持", "整理候補", "差分あり", "情報不足"
F_GUARD, F_RECORD, F_USED, F_OLD_ONLY, F_LOOK = (
    "保護",
    "研究の記録",
    "使用中",
    "記録からのみ参照",
    "要調査",
)

# AGENTS.md 3章が「動かさない・読むだけ・ゆうきさんが決める」としている場所
GUARDED = {
    "archive": "読むだけの場所（AGENTS.md 3章）",
    "scripts": "旧テストが場所を確かめているので動かさない（AGENTS.md 3章）",
    "artifacts": "旧テストが場所を確かめているので動かさない（AGENTS.md 3章）",
    "bench": "共通の物差し。ゆうきさんが決める（AGENTS.md 3章）",
}
THEME_RECORDS = ("CARD.md", "claims.toml", "replications.toml", "discussion.md")
CACHE_PARTS = ("__pycache__", ".pytest_cache", ".ruff_cache", ".ipynb_checkpoints", ".DS_Store")
CACHE_SUFFIXES = (".pyc", ".pyo", ".egg-info")
TEXT_SUFFIXES = {
    ".py", ".c", ".h", ".md", ".toml", ".yml", ".yaml", ".cfg", ".ini",
    ".txt", ".sh", ".html", ".js", ".css", ".json",
}  # fmt: skip
TEXT_NAMES = {"Makefile"}
MAX_TEXT = 1_000_000
MAX_JSON = 256_000
TOKEN = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_.\-/]*")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# 「`exp1.sh`〜`exp12.sh`」のように、番号の端だけ書いた並び
SERIES = re.compile(r"([A-Za-z_][A-Za-z0-9_\-/]*?)(\d+)(\.[A-Za-z0-9]+)`?\s*[〜～~]\s*`?\1(\d+)\3")
# pip の配布名と import する名前が違うもの（この repo で使うものだけ）
IMPORT_NAME = {"snntorch": "snntorch", "pytest-xdist": "xdist"}
# import 文には出てこないが要るもの（コマンドとして使う、別のライブラリが中から使う）
NOT_IMPORTED_BY_DESIGN = {"ruff", "pytest-xdist", "uvicorn", "httpx", "wheel", "setuptools"}
# 自動で作り直すファイル。main に入れるたびに中身が変わるので、ブランチとの違いに数えない
GENERATED = {"research/INDEX.md"}


# ---------------------------------------------------------------- git


class Git:
    """読み取り用の git 呼び出し。失敗は例外ではなく None や False で返す。"""

    def __init__(self, repo: Path):
        self.repo = repo

    def run(
        self, *args: str, timeout: int = 600, stdin: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-c", "core.quotepath=off", *args],
            cwd=self.repo,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )

    def out(self, *args: str) -> str | None:
        done = self.run(*args)
        return done.stdout.strip() if done.returncode == 0 else None

    def commit(self, rev: str) -> str | None:
        return self.out("rev-parse", "-q", "--verify", f"{rev}^{{commit}}")

    def history(self, tip: str) -> dict[str, list[str]]:
        """tip からたどれるコミット → その親。"""
        lines = (self.out("rev-list", "--parents", tip) or "").splitlines()
        return {line.split()[0]: line.split()[1:] for line in lines}

    def stamps(self, shas: list[str]) -> dict[str, int]:
        """コミット → 最後に手が入った時刻。"""
        done = self.run(
            "log", "--no-walk=unsorted", "--format=%H %ct", "--stdin", stdin="\n".join(shas)
        )
        pairs = (line.split() for line in done.stdout.splitlines()) if done.returncode == 0 else ()
        return {sha: int(stamp) for sha, stamp in pairs}

    def changed(self, a: str, b: str) -> set[str] | None:
        """a と b の木のあいだで違うパス（中身は読まない）。"""
        done = self.run("diff-tree", "-r", "--no-renames", "--name-only", "-z", a, b)
        if done.returncode != 0:
            return None
        return {p for p in done.stdout.split("\0") if p}


def _iso(stamp: str | None) -> str | None:
    if not stamp:
        return None
    return dt.datetime.fromtimestamp(int(stamp), dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- GitHub（読むだけ）


def _api_page(repo_slug: str, path: str, page: int) -> list:
    """GitHub の一覧を1ページ読む。gh があれば gh、なければ直接。失敗は例外。"""
    query = f"repos/{repo_slug}/{path}{'&' if '?' in path else '?'}per_page=100&page={page}"
    if shutil.which("gh"):
        done = subprocess.run(
            ["gh", "api", query], capture_output=True, text=True, timeout=120, check=False
        )
        if done.returncode != 0:
            raise RuntimeError(done.stderr.strip()[:200] or "gh api failed")
        data = json.loads(done.stdout)
    else:
        request = urllib.request.Request(f"https://api.github.com/{query}")
        request.add_header("Accept", "application/vnd.github+json")
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, list):
        raise RuntimeError("unexpected answer from GitHub")
    return data


def _api_all(repo_slug: str, path: str) -> list:
    """最後のページまで読む。途中で失敗したら全体を失敗にする（途中までを全部と数えない）。"""
    items: list = []
    for page in range(1, 200):
        chunk = _api_page(repo_slug, path, page)
        items.extend(chunk)
        if len(chunk) < 100:
            return items
    raise RuntimeError("too many pages")


def slim_pull(raw: dict) -> dict:
    head, base = raw.get("head") or {}, raw.get("base") or {}
    return {
        "number": raw.get("number"),
        "state": raw.get("state"),
        "merged": bool(raw.get("merged_at")),
        "draft": bool(raw.get("draft")),
        "head_ref": head.get("ref"),
        "head_sha": head.get("sha"),
        "head_repo": (head.get("repo") or {}).get("full_name"),
        "base_ref": base.get("ref"),
        "base_repo": (base.get("repo") or {}).get("full_name"),
        "merge_commit": raw.get("merge_commit_sha"),
    }


def repo_slug_of(git: Git) -> str | None:
    url = git.out("remote", "get-url", "origin") or ""
    match = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    return f"{match.group(1)}/{match.group(2)}" if match else os.environ.get("GITHUB_REPOSITORY")


def fetch_remote(git: Git, problems: list[str]) -> bool:
    """リモートのブランチとタグを refs/inventory/ に写す。中身（blob）は取らない。"""
    # すでに「中身は必要なときに取る」形の手元コピーなら、そのまま中身なしで写す（設定は変えない）
    slim = ["--filter=blob:none"] if git.out("config", "remote.origin.promisor") == "true" else []
    done = git.run(
        "fetch", "--quiet", "--prune", "--no-tags", *slim, "origin",
        f"+refs/heads/*:{MIRROR}/heads/*", f"+refs/tags/*:{MIRROR}/tags/*",
    )  # fmt: skip
    if done.returncode != 0:
        problems.append(f"リモートのブランチとタグを取れなかった: {done.stderr.strip()[:200]}")
        return False
    return True


def fetch_github(slug: str | None, problems: list[str]) -> tuple[list | None, dict | None]:
    """PR の一覧と、ブランチごとの保護の有無。取れなかったものは None。"""
    if not slug:
        problems.append("GitHub 上の場所（owner/repo）が分からないので、PR と保護の情報は未取得")
        return None, None
    pulls: list | None
    protection: dict | None
    try:
        pulls = [slim_pull(p) for p in _api_all(slug, "pulls?state=all")]
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        problems.append(f"PR の一覧を取れなかった: {str(error)[:200]}")
        pulls = None
    try:
        protection = {b["name"]: bool(b.get("protected")) for b in _api_all(slug, "branches")}
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        problems.append(f"ブランチの保護の情報を取れなかった: {str(error)[:200]}")
        protection = None
    return pulls, protection


# ---------------------------------------------------------------- ブランチ


def read_refs(git: Git, namespace: str) -> dict[str, str]:
    """namespace（末尾は /）の下の名前 → コミット。注釈つきタグはコミットまでたどる。"""
    text = git.out(
        "for-each-ref", "--format=%(refname)%00%(objectname)%00%(*objectname)", namespace
    )
    refs: dict[str, str] = {}
    for line in (text or "").splitlines():
        name, sha, peeled = line.split("\0")
        refs[name[len(namespace) :]] = peeled or sha
    return refs


def read_old_list(text: str) -> list[tuple[str, str]]:
    found = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{40})`", text, flags=re.MULTILINE)
    return [(name, sha) for name, sha in found]


def _squash_holds(
    git: Git, tip: str, merge_commit: str | None, main: dict[str, list[str]]
) -> str | None:
    """PR をまとめて入れたコミットが、ブランチが変えたファイルを先端と同じ中身で持つか。

    持っていれば None。持っていなければ、その理由。木だけを比べ、ファイルの中身は読まない。
    """
    if not merge_commit or merge_commit not in main:
        return "PR を入れたコミットが main の履歴にない"
    merged, parents = merge_commit, main[merge_commit]
    base = git.out("merge-base", parents[0], tip) if parents else None
    if not base:
        return "ブランチと main の分かれ目が分からない"
    touched, differs = git.changed(base, tip), git.changed(tip, merged)
    if touched is None or differs is None:
        return "木を比べられなかった"
    left = sorted((touched & differs) - GENERATED)
    if left:
        count = f"ブランチが変えた {len(left)} ファイル"
        return f"{count}の中身が、main に入ったものと違う（例: {left[0]}）"
    return None


def classify_branches(
    git: Git,
    refs: dict[str, str],
    tags: dict[str, str],
    pulls: list[dict] | None,
    protection: dict[str, bool] | None,
    old_list: list[tuple[str, str]],
    default: str = "main",
    slug: str | None = None,
) -> dict:
    """ブランチごとの判定と、旧一覧（archive/BRANCHES.md）との照合。"""
    problems: list[str] = []
    default_tip = refs.get(default)
    shallow = git.out("rev-parse", "--is-shallow-repository") == "true"
    if shallow:
        problems.append(
            "手元の履歴が浅い（shallow）ので、main に入っているかを確かめられない。"
            "git fetch --unshallow --filter=blob:none origin のあとでやり直す"
        )
    if not default_tip:
        problems.append(f"既定ブランチ {default} が見つからない")
    stamps = git.stamps(sorted(set(refs.values())))
    as_of = stamps.get(default_tip, 0) if default_tip else 0
    main = git.history(default_tip) if default_tip and not shallow else {}

    by_head: dict[str, list[dict]] = defaultdict(list)
    open_bases: set[str] = set()
    for pull in pulls or []:
        own = slug is None or pull["head_repo"] == slug  # フォークの同名ブランチは数えない
        if own and pull["head_ref"]:
            by_head[pull["head_ref"]].append(pull)
        if pull["state"] == "open" and pull["base_ref"]:
            open_bases.add(pull["base_ref"])
    recorded = dict(old_list)

    items = []
    for name in sorted(refs):
        tip = refs[name]
        mine = sorted(by_head.get(name, []), key=lambda p: p["number"])
        stamp = stamps.get(tip, 0)
        ahead = None
        if main and tip not in main:
            ahead = git.out("rev-list", "--count", f"{default_tip}..{tip}")
        item = {
            "name": name,
            "sha": tip,
            "last_commit": _iso(str(stamp)) if stamp else None,
            "not_in_main": 0 if tip in main else int(ahead) if ahead else None,
            "prs": [
                {"number": p["number"], "state": "merged" if p["merged"] else p["state"]}
                for p in mine
            ],
            "protected": None if protection is None else protection.get(name),
            "in_old_list": name in recorded,
        }
        item["verdict"], item["reason"] = _branch_verdict(
            git, name, tip, mine, item, default, main, pulls is None,
            open_bases, recorded.get(name), as_of, stamp,
        )  # fmt: skip
        items.append(item)

    old = []
    for name, sha in old_list:
        current = refs.get(name)
        tag = tags.get(OLD_TAG_PREFIX + name)
        if current is None:
            state = "消滅（退避タグあり）" if tag else "消滅（退避タグなし）"
        elif current != sha:
            state = "先端が一覧と違う"
        else:
            state = "一覧どおり"
        old.append(
            {
                "name": name,
                "recorded": sha,
                "current": current,
                "tag": tag,
                "tag_matches_recorded": None if tag is None else tag == sha,
                "state": state,
            }
        )
    counts = Counter(item["verdict"] for item in items)
    return {
        "status": "ok"
        if not problems and pulls is not None and protection is not None
        else "一部未取得",
        "problems": problems,
        "default": default,
        "default_sha": default_tip,
        "as_of": _iso(str(as_of)) if as_of else None,
        "ignored_when_comparing": sorted(GENERATED),
        "branch_count": len(items),
        "tag_count": len(tags),
        "pull_count": None if pulls is None else len(pulls),
        "counts": {key: counts.get(key, 0) for key in (KEEP, TIDY, DIFF, UNKNOWN)},
        "items": items,
        "old_list": old,
        "old_list_counts": dict(Counter(row["state"] for row in old)),
    }


def _branch_verdict(
    git: Git, name: str, tip: str, mine: list[dict], item: dict, default: str,
    main: dict[str, list[str]], no_pulls: bool, open_bases: set[str],
    recorded: str | None, as_of: int, stamp: int,
) -> tuple[str, str]:  # fmt: skip
    if name == default:
        return KEEP, "既定ブランチ"
    if item["protected"]:
        return KEEP, "保護つきのブランチ"
    open_pulls = [p for p in mine if p["state"] == "open"]
    if open_pulls:
        return KEEP, f"開いている PR #{open_pulls[0]['number']} の先頭"
    if name in open_bases:
        return KEEP, "開いている PR の土台"
    if recorded and recorded != tip:
        return DIFF, f"旧一覧のコミット {recorded[:8]} と今の先端が違う"
    if not main:
        return UNKNOWN, "履歴が浅い、または既定ブランチがなく、main に入っているかを確かめられない"
    if no_pulls:
        return UNKNOWN, "PR の一覧を取れなかった"
    if item["protected"] is None:
        return UNKNOWN, "保護の有無を取れなかった"
    if tip in main:
        return TIDY, "先端が main の履歴に入っている"
    merged = [p for p in mine if p["merged"]]
    into_default = [p for p in merged if p["base_ref"] == default]
    same_tip = [p for p in into_default if p["head_sha"] == tip]
    if same_tip:
        pull = same_tip[-1]
        why_not = _squash_holds(git, tip, pull["merge_commit"], main)
        if why_not is None:
            return TIDY, f"PR #{pull['number']} で main に入り、そのあとコミットは足されていない"
        return DIFF, f"PR #{pull['number']} は main に入ったが、{why_not}"
    if into_default:
        return (
            DIFF,
            f"PR #{into_default[-1]['number']} が main に入ったあとに、コミットが足されている",
        )
    if merged:
        pull = merged[-1]
        return DIFF, f"PR #{pull['number']} の入り先は main ではなく {pull['base_ref']}"
    count = item["not_in_main"]
    if as_of and stamp and as_of - stamp <= RECENT_DAYS * 86400:
        return KEEP, f"main にない作業が {count} コミットあり、{RECENT_DAYS} 日以内に動いている"
    closed = [p for p in mine if p["state"] == "closed"]
    if closed:
        return (
            DIFF,
            f"main にない作業が {count} コミット（PR #{closed[-1]['number']} は入れずに閉じた）",
        )
    return DIFF, f"main にない作業が {count} コミット（PR なし）"


# ---------------------------------------------------------------- ファイル


def list_files(git: Git, rev: str = "HEAD") -> list[tuple[str, str, int]]:
    """(パス, 中身のハッシュ, 大きさ) の一覧。Git が管理しているものだけ。"""
    done = git.run("ls-tree", "-r", "-l", "-z", rev)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip())
    files = []
    for entry in done.stdout.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        _mode, kind, sha, size = meta.split()
        if kind == "blob":
            files.append((path, sha, int(size)))
    return files


def _area(path: str) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "(直下)"
    if parts[0] == "research" and len(parts) > 2:
        return f"research/{parts[1]}"
    return parts[0]


def _theme(path: str) -> str | None:
    parts = path.split("/")
    return parts[1] if parts[0] == "research" and len(parts) > 2 else None


def _is_cache(path: str) -> bool:
    parts = path.split("/")
    return any(p in CACHE_PARTS for p in parts) or path.endswith(CACHE_SUFFIXES)


def _is_record_place(path: str) -> bool:
    """名前が出てきても「いま使っている」とは言えない場所（古い報告・結果・自動生成の一覧）。"""
    parts = path.split("/")
    if parts[0] in ("archive", "artifacts"):
        return True
    if parts[0] == "research" and (len(parts) == 2 or parts[2] in ("results", "notes")):
        return True
    return path in ("CHANGELOG.md", "PACKAGE_MANIFEST.json", "PACKAGE_CONTENTS.md")


def _readable(path: str, size: int) -> bool:
    name = posixpath.basename(path)
    suffix = posixpath.splitext(name)[1]
    if name not in TEXT_NAMES and suffix not in TEXT_SUFFIXES:
        return False
    if size > MAX_TEXT:
        return False
    if suffix == ".json":
        parts = path.split("/")
        in_data = parts[0] == "artifacts" or (len(parts) > 2 and parts[2] == "results")
        return size <= MAX_JSON and not in_data
    return True


def _entry_reason(path: str, testpaths: list[str]) -> str | None:
    """参照がなくても使われているとみなす入口。"""
    parts = path.split("/")
    name = parts[-1]
    if len(parts) == 1:
        return "リポジトリ直下のファイル"
    if parts[0] == ".github":
        return "GitHub の設定・ワークフロー"
    if parts[0] == "tools":
        return "手で動かす道具"
    if name in ("__init__.py", "__main__.py", "conftest.py"):
        return "Python が自動で読む"
    if name == ".gitkeep":
        return "空フォルダを残すための印"
    if name.startswith("test_") and name.endswith(".py"):
        if any(path.startswith(t.rstrip("/") + "/") for t in testpaths):
            return "pytest が自動で集めるテスト"
        return "テーマのテスト（手で動かす）"
    if parts[0] == "research" and parts[1] == "_template":
        return "新しいテーマのひな形"
    if parts[0] == "docs":
        return "全員で使う読み物"
    if parts[0] == "examples":
        return "手で動かす例"
    return None


class Scan:
    """管理されているファイルを一度だけ読み、どこから名前が出るかを集める。"""

    def __init__(self, repo: Path, files: list[tuple[str, str, int]]):
        self.repo = repo
        self.files = files
        self.paths = {path for path, _, _ in files}
        self.dirs: set[str] = set()
        for path in self.paths:
            parent = posixpath.dirname(path)
            while parent and parent not in self.dirs:
                self.dirs.add(parent)
                parent = posixpath.dirname(parent)
        self.top_dirs = {d for d in self.dirs if "/" not in d}
        self.modules: dict[str, list[str]] = defaultdict(list)  # 名前 → foo.py / foo/__init__.py
        for path in self.paths:
            if path.endswith("/__init__.py"):
                self.modules[posixpath.basename(posixpath.dirname(path))].append(path)
            elif path.endswith(".py"):
                self.modules[posixpath.basename(path)[:-3]].append(path)
        self.refs: dict[str, dict[str, str]] = defaultdict(dict)  # 使われる側 → {使う側: どう}
        self.dir_refs: dict[str, set[str]] = defaultdict(set)
        self.imports: dict[str, Counter] = defaultdict(Counter)  # 外の名前 → 場所ごとの数
        self.unread: list[str] = []

    def add(self, target: str, source: str, how: str) -> None:
        if target != source and target in self.paths:
            self.refs[target].setdefault(source, how)

    def run(self) -> None:
        for path, _, size in self.files:
            if not _readable(path, size):
                continue
            try:
                text = (self.repo / path).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                self.unread.append(path)
                continue
            self._tokens(path, text)
            if path.endswith(".py"):
                self._python(path, text)
        self._package_data()

    def _tokens(self, source: str, text: str) -> None:
        here = posixpath.dirname(source)
        theme = _theme(source)
        bases = [here] if here else []
        if theme:
            bases.append(f"research/{theme}")
        bases.append("research")
        near = [here] if here else []  # 名前だけのときに探す場所
        if theme:
            near += [f"research/{theme}/code", f"research/{theme}"]
        tokens = set(TOKEN.findall(text))
        for stem, first, ext, last in SERIES.findall(text):  # `exp1.sh`〜`exp12.sh`
            if int(first) < int(last) <= int(first) + 200:
                tokens.update(f"{stem}{n}{ext}" for n in range(int(first), int(last) + 1))
        for token in tokens:
            plain = token.rstrip(".,:;/").removeprefix("./")
            if "/" not in plain and "." not in plain:
                continue
            if "/" not in plain:  # 名前だけ → 同じフォルダか、そのテーマのコード
                for folder in near:
                    if f"{folder}/{plain}" in self.paths:
                        self.add(f"{folder}/{plain}", source, "名前で名指し")
                        break
                continue
            candidates = [posixpath.normpath(plain)]
            candidates += [posixpath.normpath(posixpath.join(b, plain)) for b in bases]
            for candidate in candidates:
                if candidate in self.paths:
                    self.add(candidate, source, "パスで名指し")
                    break
                if candidate in self.dirs and candidate.count("/") >= 1:
                    self.dir_refs[candidate].add(source)
                    break

    def _python(self, source: str, text: str) -> None:
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return
        names: set[str] = set()
        dynamic = False
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    self._relative(source, node)
                elif node.module:
                    names.add(node.module)
                    names.update(f"{node.module}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Attribute) and node.attr in ("import_module", "__import__"):
                dynamic = True
            elif isinstance(node, ast.Name) and node.id == "__import__":
                dynamic = True
        how = "import"
        if dynamic:  # importlib で読むとき、名前は文字列で書かれる
            strings = {
                n.value for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
            }  # fmt: skip
            names.update(s for s in strings if IDENT.match(s) and s in self.modules)
        for name in sorted(names):
            self._module(source, name, text, how)

    def _relative(self, source: str, node: ast.ImportFrom) -> None:
        base = posixpath.dirname(source)
        for _ in range(node.level - 1):
            base = posixpath.dirname(base)
        stem = posixpath.join(base, *(node.module or "").split(".")) if node.module else base
        for tail in [""] + [alias.name for alias in node.names]:
            target = posixpath.join(stem, tail) if tail else stem
            self.add(f"{target}.py", source, "import")
            self.add(f"{target}/__init__.py", source, "import")

    def _module(self, source: str, dotted: str, text: str, how: str) -> None:
        parts = dotted.split(".")
        top = parts[0]
        if top == "sparkbrain":  # src/ の下のパッケージ
            for depth in range(len(parts), 0, -1):
                stem = "src/" + "/".join(parts[:depth])
                self.add(f"{stem}.py", source, how)
                self.add(f"{stem}/__init__.py", source, how)
            return
        rooted = "/".join(parts)  # scripts.foo のように、リポジトリ直下から数える書き方
        if f"{rooted}.py" in self.paths or top in self.top_dirs:
            for depth in range(len(parts), 0, -1):
                stem = "/".join(parts[:depth])
                self.add(f"{stem}.py", source, how)
                self.add(f"{stem}/__init__.py", source, how)
            return
        here = posixpath.dirname(source)
        options = self.modules.get(top, [])
        same = [p for p in options if posixpath.dirname(p) in (here, f"{here}/{top}")]
        if top in sys.stdlib_module_names and not same:
            return
        if not options:
            if IDENT.match(top):
                self.imports[top][_area(source)] += 1
            return
        if same:
            chosen, label = same, how
        else:
            # sys.path に足したフォルダ。フォルダ名（テーマ名や scripts）が書かれているものを選ぶ
            named = [p for p in options if _folder_key(p) in text]
            chosen = named or options
            label = how if named or len(options) == 1 else f"{how}（同じ名前が複数あり、候補）"
        for path in chosen:
            self.add(path, source, label)

    def _package_data(self) -> None:
        """pyproject.toml の package-data（配るときに同梱する HTML や JS）。"""
        try:
            config = tomllib.loads((self.repo / "pyproject.toml").read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            return
        data = config.get("tool", {}).get("setuptools", {}).get("package-data", {})
        for package, patterns in data.items():
            base = "src/" + package.replace(".", "/")
            for path in self.paths:
                if path.startswith(base + "/") and any(
                    fnmatch.fnmatch(path[len(base) + 1 :], pattern) for pattern in patterns
                ):
                    self.add(path, "pyproject.toml", "配るときに同梱する設定")


def _folder_key(path: str) -> str:
    """そのファイルのフォルダを、他と見分ける名前（テーマ名、または先頭のフォルダ名）。"""
    return _theme(path) or path.split("/")[0]


def _testpaths(repo: Path) -> list[str]:
    try:
        config = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return ["tests"]
    return list(
        config.get("tool", {}).get("pytest", {}).get("ini_options", {}).get("testpaths", [])
    )


def classify_files(git: Git, rev: str = "HEAD") -> dict:
    files = list_files(git, rev)
    scan = Scan(git.repo, files)
    scan.run()
    testpaths = _testpaths(git.repo)

    by_sha: dict[str, list[str]] = defaultdict(list)
    for path, sha, size in files:
        if size:
            by_sha[sha].append(path)

    items = []
    for path, sha, size in sorted(files):
        sources = scan.refs.get(path, {})
        live = sorted(s for s in sources if not _is_record_place(s))
        old = sorted(s for s in sources if _is_record_place(s))
        folder = _nearest_dir_ref(path, scan.dir_refs)
        entry = _entry_reason(path, testpaths)
        verdict, reason = _file_verdict(path, live, old, entry, folder)
        items.append(
            {
                "path": path,
                "size": size,
                "area": _area(path),
                "verdict": verdict,
                "reason": reason,
                "used_by": live[:5],
                "used_by_count": len(live),
                "named_in_records": len(old),
                "how": sources[live[0]] if live else None,
                "folder_named_by": folder,
                "same_content": len(by_sha[sha]) if size else 1,
                "cache": _is_cache(path),
            }
        )

    area_size: Counter = Counter()
    area_count: Counter = Counter()
    ext_size: Counter = Counter()
    ext_count: Counter = Counter()
    for path, _, size in files:
        suffix = posixpath.splitext(path)[1] or "(なし)"
        area_size[_area(path)] += size
        area_count[_area(path)] += 1
        ext_size[suffix] += size
        ext_count[suffix] += 1
    sizes = {path: size for path, _, size in files}
    duplicates = [
        {"size": sizes[paths[0]], "copies": len(paths), "paths": sorted(paths)}
        for paths in by_sha.values()
        if len(paths) > 1
    ]
    duplicates.sort(key=lambda d: (-(d["copies"] - 1) * d["size"], d["paths"][0]))

    counts = Counter(item["verdict"] for item in items)
    return {
        "status": "ok",
        "rev": git.commit(rev),
        "file_count": len(files),
        "total_bytes": sum(sizes.values()),
        "unreadable": sorted(scan.unread),
        "counts": {
            key: counts.get(key, 0) for key in (F_GUARD, F_RECORD, F_USED, F_OLD_ONLY, F_LOOK)
        },
        "by_area": [
            {"area": a, "bytes": b, "files": area_count[a]} for a, b in area_size.most_common()
        ],
        "by_suffix": [
            {"suffix": s, "bytes": b, "files": ext_count[s]} for s, b in ext_size.most_common(12)
        ],
        "duplicates": {
            "groups": len(duplicates),
            "extra_bytes": sum((d["copies"] - 1) * d["size"] for d in duplicates),
            "largest": duplicates[:20],
        },
        "tracked_caches": sorted(item["path"] for item in items if item["cache"]),
        "theme_links": _theme_links(scan),
        "dependencies": _dependencies(git.repo, scan),
        "items": items,
    }


def _nearest_dir_ref(path: str, dir_refs: dict[str, set[str]]) -> str | None:
    parent = posixpath.dirname(path)
    while parent:
        outside = [s for s in dir_refs.get(parent, ()) if not s.startswith(parent + "/")]
        if outside:
            return f"{parent} ← {sorted(outside)[0]}"
        parent = posixpath.dirname(parent)
    return None


def _file_verdict(
    path: str, live: list[str], old: list[str], entry: str | None, folder: str | None
) -> tuple[str, str]:
    parts = path.split("/")
    if parts[0] in GUARDED and len(parts) > 1:
        used = f"。現役の {len(live)} ファイルから参照" if live else ""
        return F_GUARD, GUARDED[parts[0]] + used
    if parts[0] == "research" and len(parts) > 2 and parts[1] != "_template":
        if parts[2] in ("results", "notes") or (len(parts) == 3 and parts[2] in THEME_RECORDS):
            return F_RECORD, "テーマの記録。うまくいかなかった結果も消さない（AGENTS.md 6章）"
    if path == "research/INDEX.md":
        return F_USED, "自動生成の索引（tools/claims.py index）"
    if entry:
        return F_USED, entry
    if live:
        return F_USED, f"現役の {len(live)} ファイルから参照（例: {live[0]}）"
    if old:
        return F_OLD_ONLY, f"古い報告や結果の {len(old)} ファイルにだけ名前がある（例: {old[0]}）"
    if folder:
        return F_LOOK, f"名指しの参照なし。フォルダごとの参照はある（{folder}）"
    return F_LOOK, "参照が見つからない。動的な読み込み・手で打つコマンド・過去の再現手順を確かめる"


def _theme_links(scan: Scan) -> list[dict]:
    """テーマ A のコードを、別のテーマ B が読み込んで使っている組。"""
    links: dict[tuple[str, str], set[str]] = defaultdict(set)
    for target, sources in scan.refs.items():
        owner = _theme(target)
        if not owner or "/code/" not in target:
            continue
        for source in sources:
            user = _theme(source)
            if user and user != owner and not _is_record_place(source):
                links[(owner, user)].add(target)
    return [
        {"theme": owner, "used_by": user, "files": len(files), "example": sorted(files)[0]}
        for (owner, user), files in sorted(links.items())
    ]


def _dependencies(repo: Path, scan: Scan) -> dict:
    """pyproject.toml に書いた依存と、実際に import している外の名前を並べる。"""
    try:
        project = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    except (OSError, tomllib.TOMLDecodeError, KeyError):
        return {"status": "pyproject.toml を読めなかった"}
    declared: dict[str, list[str]] = defaultdict(list)
    groups = {"(基本)": project.get("dependencies", [])}
    groups.update(project.get("optional-dependencies", {}))
    for group, requirements in groups.items():
        for requirement in requirements:
            name = re.split(r"[<>=!~\[; ]", requirement, maxsplit=1)[0].strip().lower()
            declared[name].append(group)
    imported = {name.lower(): dict(areas) for name, areas in scan.imports.items()}
    unused = sorted(
        name for name in declared
        if IMPORT_NAME.get(name, name.replace("-", "_")) not in imported
        and name not in NOT_IMPORTED_BY_DESIGN
    )  # fmt: skip
    known = {IMPORT_NAME.get(name, name.replace("-", "_")) for name in declared}
    undeclared = {name: areas for name, areas in sorted(imported.items()) if name not in known}
    return {
        "status": "ok",
        "declared": {name: groups for name, groups in sorted(declared.items())},
        "declared_but_never_imported": unused,
        "imported_but_not_declared": undeclared,
    }


# ---------------------------------------------------------------- まとめ


def _mb(size: int) -> str:
    return f"{size / 1_000_000:.1f} MB"


def render_summary(report: dict) -> str:
    lines = ["# 棚卸しの要約", ""]
    lines.append(
        "この一覧は読み取りだけで作った材料です。何も消していません。"
        "「整理候補」「要調査」は、片づけてよいという意味ではありません。"
    )
    lines += ["", f"- 調べたコミット: `{report['head']}`（{report['head_time']}）"]
    branches, files = report.get("branches"), report.get("files")
    if branches:
        lines += ["", "## ブランチ", ""]
        for problem in branches["problems"]:
            lines.append(f"- **未取得**: {problem}")
        counts = branches["counts"]
        lines.append(
            f"- リモートのブランチ {branches['branch_count']} 本、タグ {branches['tag_count']} 個、"
            f"PR {branches['pull_count'] if branches['pull_count'] is not None else '未取得'} 件"
        )
        lines.append("- " + "、".join(f"{key} {counts[key]} 本" for key in counts))
        old = branches["old_list"]
        if old:
            states = "、".join(
                f"{k} {v} 本" for k, v in sorted(branches["old_list_counts"].items())
            )
            tagged = sum(1 for row in old if row["tag"])
            lines.append(
                f"- 旧一覧（{OLD_LIST}）の {len(old)} 本: {states}。退避タグがあるのは {tagged} 本"
            )
        for verdict in (DIFF, UNKNOWN, KEEP):
            rows = [item for item in branches["items"] if item["verdict"] == verdict]
            if rows:
                lines += ["", f"### {verdict}（{len(rows)} 本）", ""]
                lines += [f"- `{item['name']}`: {item['reason']}" for item in rows[:40]]
                if len(rows) > 40:
                    lines.append(f"- ほか {len(rows) - 40} 本（inventory.json）")
        rows = [item for item in branches["items"] if item["verdict"] == TIDY]
        if rows:
            groups = Counter(item["name"].split("/")[0] for item in rows)
            lines += ["", f"### {TIDY}（{len(rows)} 本）", ""]
            lines.append(
                "- 名前の先頭ごと: " + "、".join(f"{k} {v}" for k, v in groups.most_common())
            )
            lines.append("- 1本ずつの根拠は inventory.json。消す前に先端をもう一度照らすこと")
    if files:
        lines += ["", "## ファイル", ""]
        lines.append(
            f"- 管理しているファイル {files['file_count']} 個、合計 {_mb(files['total_bytes'])}"
        )
        counts = files["counts"]
        lines.append("- " + "、".join(f"{key} {counts[key]} 個" for key in counts))
        dup = files["duplicates"]
        extra = _mb(dup["extra_bytes"])
        lines.append(f"- 中身がまったく同じファイル: {dup['groups']} 組、重なっている分は {extra}")
        lines.append(f"- 誤って管理しているキャッシュ: {len(files['tracked_caches'])} 個")
        if files["unreadable"]:
            lines.append(f"- 読めなかったファイル: {len(files['unreadable'])} 個（参照は不明）")
        lines += [
            "",
            "### 大きい場所（上位10）",
            "",
            "| 場所 | 大きさ | ファイル |",
            "|---|---|---|",
        ]
        lines += [
            f"| `{row['area']}` | {_mb(row['bytes'])} | {row['files']} |"
            for row in files["by_area"][:10]
        ]
        lines += ["", "### 種類ごと（上位6）", "", "| 種類 | 大きさ | ファイル |", "|---|---|---|"]
        lines += [
            f"| `{row['suffix']}` | {_mb(row['bytes'])} | {row['files']} |"
            for row in files["by_suffix"][:6]
        ]
        if files["theme_links"]:
            lines += ["", "### 別のテーマから使われているコード（フォルダごと動かさない）", ""]
            lines += [
                f"- `research/{row['theme']}` ← `research/{row['used_by']}`"
                f"（{row['files']} ファイル、例: `{row['example']}`）"
                for row in files["theme_links"]
            ]
        look = [item for item in files["items"] if item["verdict"] in (F_LOOK, F_OLD_ONLY)]
        if look:
            areas = Counter(item["area"] for item in look)
            lines += ["", f"### 要調査・記録からのみ参照（{len(look)} 個）", ""]
            lines.append("- 場所ごと: " + "、".join(f"`{k}` {v}" for k, v in areas.most_common(12)))
            code = [item for item in look if item["path"].endswith((".py", ".c", ".sh"))]
            lines += [f"- `{item['path']}`: {item['reason']}" for item in code[:25]]
            if len(code) > 25:
                lines.append(f"- コードはほか {len(code) - 25} 個（inventory.json）")
        deps = files["dependencies"]
        if deps.get("status") == "ok":
            lines += ["", "### 依存ライブラリ", ""]
            unused = "、".join(deps["declared_but_never_imported"]) or "なし"
            lines.append(f"- 書いてあるが import が見つからない: {unused}")
            loose = deps["imported_but_not_declared"]
            text = "、".join(f"{k}（{'、'.join(sorted(v))}）" for k, v in loose.items()) or "なし"
            lines.append(f"- import しているが書いていない: {text}")
    return "\n".join(lines) + "\n"


def build_report(repo: Path, only: str | None, offline: bool) -> dict:
    git = Git(repo)
    head = git.commit("HEAD")
    report: dict = {
        "schema": SCHEMA,
        "head": head,
        "head_time": _iso(git.out("log", "-1", "--format=%ct", "HEAD")),
    }
    if only in (None, "branches"):
        problems: list[str] = []
        if offline:
            problems.append("--offline: リモートと GitHub を読んでいない（前に写した分を使う）")
            pulls, protection = None, None
        else:
            if not fetch_remote(git, problems):
                report["branches"] = {
                    "status": "未取得", "problems": problems, "branch_count": None,
                    "tag_count": None, "pull_count": None, "items": [], "old_list": [],
                    "old_list_counts": {}, "counts": dict.fromkeys((KEEP, TIDY, DIFF, UNKNOWN), 0),
                }  # fmt: skip
                pulls = protection = None
            else:
                pulls, protection = fetch_github(repo_slug_of(git), problems)
        if "branches" not in report:
            old_text = git.out("show", f"HEAD:{OLD_LIST}") or ""
            result = classify_branches(
                git,
                read_refs(git, f"{MIRROR}/heads/"),
                read_refs(git, f"{MIRROR}/tags/"),
                pulls,
                protection,
                read_old_list(old_text),
                slug=repo_slug_of(git),
            )
            result["problems"] = problems + result["problems"]
            if problems:
                result["status"] = "一部未取得"
            report["branches"] = result
    if only in (None, "files"):
        report["files"] = classify_files(git)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="リポジトリの棚卸し（読み取りだけ）")
    parser.add_argument(
        "--out", help="inventory.json と SUMMARY.md を置くフォルダ（リポジトリの外）"
    )
    parser.add_argument("--only", choices=("branches", "files"), help="片方だけ調べる")
    parser.add_argument("--offline", action="store_true", help="リモートと GitHub を読まない")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve() if args.out else None
    if out and (out == ROOT or ROOT in out.parents):
        print(
            "--out はリポジトリの外のフォルダにしてください（main に結果を置かない）",
            file=sys.stderr,
        )
        return 2
    report = build_report(ROOT, args.only, args.offline)
    summary = render_summary(report)
    if not out:
        print(summary)
        return 0
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "SUMMARY.md").write_text(summary, encoding="utf-8")
    print(f"{out / 'SUMMARY.md'}\n{out / 'inventory.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
