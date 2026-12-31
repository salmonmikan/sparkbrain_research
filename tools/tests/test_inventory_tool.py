"""tools/inventory.py（読み取りだけの棚卸し）の判定を、小さな作り物のリポジトリで確かめる。"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DAY = 86400
START = 1_800_000_000


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "sparkbrain_inventory_tool", ROOT / "tools/inventory.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


inventory = _load_tool()


class Repo:
    """日付を決め打ちにした一時リポジトリ。"""

    def __init__(self, path: Path):
        self.path = path
        self.clock = START
        path.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        stamp = f"{self.clock} +0000"
        env = {
            **os.environ,
            "GIT_AUTHOR_DATE": stamp,
            "GIT_COMMITTER_DATE": stamp,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            cwd=self.path, env=env, capture_output=True, text=True, check=True,
        )  # fmt: skip
        return done.stdout.strip()

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

    def commit(self, files: dict[str, str], days: float = 1) -> str:
        self.clock += int(days * DAY)
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")

    def branch(self, name: str, files: dict[str, str], days: float = 1) -> str:
        """main から枝を切って1コミット足し、main に戻る。"""
        self.git("checkout", "-q", "-b", name, "main")
        tip = self.commit(files, days)
        self.git("checkout", "-q", "main")
        return tip

    def squash(self, name: str, edit: dict[str, str] | None = None) -> str:
        """GitHub の「まとめて入れる」と同じ形で main に入れる。"""
        self.git("merge", "-q", "--squash", name)
        return self.commit(edit or {})


def _pull(number, head, tip, *, merged=None, state="closed", base="main"):
    return {
        "number": number, "state": state, "merged": merged is not None, "draft": False,
        "head_ref": head, "head_sha": tip, "head_repo": None, "base_ref": base,
        "base_repo": None, "merge_commit": merged,
    }  # fmt: skip


def _classify(repo: Repo, pulls, old_list=(), protection=None, tags=None):
    git = inventory.Git(repo.path)
    refs = inventory.read_refs(git, "refs/heads/")
    if protection is None:
        protection = dict.fromkeys(refs, False)
    result = inventory.classify_branches(git, refs, tags or {}, pulls, protection, list(old_list))
    return result, {item["name"]: item for item in result["items"]}


@pytest.fixture
def story(tmp_path):
    """枝の典型をひととおり持つリポジトリと、その PR の一覧。"""
    repo = Repo(tmp_path / "repo")
    first = repo.commit({"a.txt": "0\n", "research/INDEX.md": "v0\n"})
    repo.git("branch", "inside", first)
    tips, pulls = {}, []

    tips["done"] = repo.branch("done", {"done.txt": "1\n"})
    pulls.append(_pull(1, "done", tips["done"], merged=repo.squash("done")))

    before = repo.branch("more", {"more.txt": "1\n"})
    pulls.append(_pull(2, "more", before, merged=repo.squash("more")))
    repo.git("checkout", "-q", "more")
    tips["more"] = repo.commit({"more.txt": "2\n"})
    repo.git("checkout", "-q", "main")

    tips["edited"] = repo.branch("edited", {"edited.txt": "branch\n"})
    pulls.append(
        _pull(3, "edited", tips["edited"], merged=repo.squash("edited", {"edited.txt": "main\n"}))
    )

    tips["index"] = repo.branch("index", {"index.txt": "1\n", "research/INDEX.md": "branch\n"})
    pulls.append(
        _pull(4, "index", tips["index"], merged=repo.squash("index", {"research/INDEX.md": "v1\n"}))
    )

    tips["quiet"] = repo.branch("quiet", {"quiet.txt": "1\n"})
    tips["dropped"] = repo.branch("dropped", {"dropped.txt": "1\n"})
    pulls.append(_pull(5, "dropped", tips["dropped"]))
    repo.commit({"a.txt": "1\n"}, days=30)  # main だけ 30 日進める

    tips["open"] = repo.branch("open", {"open.txt": "1\n"}, days=-20)
    pulls.append(_pull(6, "open", tips["open"], state="open"))
    tips["fresh"] = repo.branch("fresh", {"fresh.txt": "1\n"}, days=15)  # main の 5 日前
    return repo, tips, pulls


def test_branch_verdicts(story):
    repo, _, pulls = story
    result, got = _classify(repo, pulls)
    verdicts = {name: item["verdict"] for name, item in got.items()}
    assert verdicts == {
        "main": "保持",
        "open": "保持",
        "fresh": "保持",
        "done": "整理候補",
        "index": "整理候補",  # 自動生成の索引だけが違うのは、違いに数えない
        "inside": "整理候補",
        "more": "差分あり",
        "edited": "差分あり",
        "quiet": "差分あり",
        "dropped": "差分あり",
    }
    assert "edited.txt" in got["edited"]["reason"]
    assert "#5" in got["dropped"]["reason"]
    assert got["inside"]["not_in_main"] == 0 and got["quiet"]["not_in_main"] == 1
    assert result["status"] == "ok"
    assert result["counts"] == {"保持": 3, "整理候補": 3, "差分あり": 4, "情報不足": 0}


def test_merged_flag_alone_is_not_enough(story):
    """PR が「入った」印だけでは候補にしない。入れたコミットを main の履歴で確かめる。"""
    repo, tips, pulls = story
    fake = [dict(p, merge_commit=tips["quiet"]) if p["number"] == 1 else p for p in pulls]
    _, got = _classify(repo, fake)
    assert got["done"]["verdict"] == "差分あり"


def test_missing_data_never_makes_candidates(story):
    repo, _, pulls = story
    for kwargs in ({"pulls": None}, {"pulls": pulls, "protection": {}}):
        protection = kwargs.pop("protection", None)
        git = inventory.Git(repo.path)
        refs = inventory.read_refs(git, "refs/heads/")
        known = dict.fromkeys(refs, False) if protection is None else None
        result = inventory.classify_branches(git, refs, {}, kwargs["pulls"], known, [])
        assert result["status"] == "一部未取得"
        assert result["counts"]["整理候補"] == 0
        others = [i for i in result["items"] if i["name"] != "main"]
        if kwargs["pulls"] is None:
            assert {i["verdict"] for i in others} == {"情報不足"}
        else:  # 保護の有無が分からないときも、開いている PR の枝は保持のまま
            assert {i["verdict"] for i in others} == {"情報不足", "保持"}


def test_old_list_is_explained(story):
    repo, tips, pulls = story
    gone, other = "1" * 40, "2" * 40
    old_list = [
        ("done", tips["done"]),
        ("quiet", other),
        ("vanished-kept", gone),
        ("vanished-lost", gone),
    ]
    tags = {"archive/branch/vanished-kept": gone}
    result, got = _classify(repo, pulls, old_list=old_list, tags=tags)
    states = {row["name"]: row["state"] for row in result["old_list"]}
    assert states == {
        "done": "一覧どおり",
        "quiet": "先端が一覧と違う",
        "vanished-kept": "消滅（退避タグあり）",
        "vanished-lost": "消滅（退避タグなし）",
    }
    assert got["quiet"]["verdict"] == "差分あり" and "旧一覧" in got["quiet"]["reason"]
    assert got["done"]["in_old_list"] is True


def test_old_list_table_is_read():
    text = (
        "| ブランチ | コミット | 日付 | PR |\n|---|---|---|---|\n"
        f"| `a/b` | `{'a' * 40}` | 2026-01-01 | #1 |\n| `c` | `{'b' * 40}` | - | - |\n"
    )
    assert inventory.read_old_list(text) == [("a/b", "a" * 40), ("c", "b" * 40)]


FILES = {
    "pyproject.toml": (
        '[project]\nname = "demo"\ndependencies = ["numpy"]\n'
        '[tool.setuptools.package-data]\n"sparkbrain.web" = ["static/*.js"]\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
    ),
    "src/sparkbrain/__init__.py": "",
    "src/sparkbrain/web/__init__.py": "",
    "src/sparkbrain/web/static/app.js": "let a = 1;\n",
    "src/sparkbrain/core.py": "import numpy\nimport yaml\n\nX = 1\n",
    "tests/test_core.py": "from sparkbrain.core import X\nimport scripts.helper\n",
    "scripts/helper.py": "Y = 1\n",
    "research/alpha/CARD.md": "手順: `run.py` と `exp1.sh`〜`exp3.sh`\n",
    "research/alpha/code/run.py": (
        "import importlib\nimport sys\nfrom pathlib import Path\n\n"
        'sys.path.insert(0, str(Path(__file__).parents[2] / "beta" / "code"))\n'
        'shared = importlib.import_module("shared_rule")\n'
        'SOURCE = Path(__file__).with_name("fast.c")\n'
    ),
    "research/alpha/code/fast.c": "int f(void) { return 1; }\n",
    "research/alpha/code/exp1.sh": "python run.py 1\n",
    "research/alpha/code/exp2.sh": "python run.py 2\n",
    "research/alpha/code/exp3.sh": "python run.py 3\n",
    "research/alpha/code/forgotten.py": "Z = 1\n",
    "research/alpha/results/exp1/result.json": '{"ok": true}\n',
    "research/alpha/notes/log.md": "古いメモ: configs/old.json を使った\n",
    "research/beta/code/shared_rule.py": "RULE = 1\n",
    "configs/old.json": "{}\n",
    "configs/copy.json": "{}\n",
    "misc/lonely.txt": "誰も呼ばない\n",
}


@pytest.fixture
def files_repo(tmp_path):
    repo = Repo(tmp_path / "files")
    repo.commit(FILES)
    return repo


def test_file_usage_paths(files_repo):
    report = inventory.classify_files(inventory.Git(files_repo.path))
    got = {item["path"]: item for item in report["items"]}
    verdicts = {path: item["verdict"] for path, item in got.items()}
    assert verdicts["src/sparkbrain/web/static/app.js"] == "使用中"  # 配るときに同梱
    assert verdicts["src/sparkbrain/core.py"] == "使用中"
    assert verdicts["scripts/helper.py"] == "保護"  # 動かさない決まりの場所
    assert "tests/test_core.py" in got["scripts/helper.py"]["used_by"]
    assert verdicts["research/alpha/code/fast.c"] == "使用中"  # 同じフォルダから名前で読む
    assert verdicts["research/beta/code/shared_rule.py"] == "使用中"  # 別テーマが文字列で読む
    for name in ("exp1.sh", "exp2.sh", "exp3.sh", "run.py"):  # カードの「〜」の並びも数える
        assert verdicts[f"research/alpha/code/{name}"] == "使用中"
    assert verdicts["research/alpha/results/exp1/result.json"] == "研究の記録"
    assert verdicts["research/alpha/notes/log.md"] == "研究の記録"
    assert verdicts["configs/old.json"] == "記録からのみ参照"
    assert verdicts["research/alpha/code/forgotten.py"] == "要調査"
    assert verdicts["misc/lonely.txt"] == "要調査"
    assert report["theme_links"] == [
        {
            "theme": "beta",
            "used_by": "alpha",
            "files": 1,
            "example": "research/beta/code/shared_rule.py",
        }
    ]
    assert [group["paths"] for group in report["duplicates"]["largest"]] == [
        ["configs/copy.json", "configs/old.json"]
    ]
    deps = report["dependencies"]  # scripts は repo の中のフォルダで、外のライブラリではない
    assert deps["declared_but_never_imported"] == []
    assert deps["imported_but_not_declared"] == {"yaml": {"src": 1}}


def test_same_input_same_output_and_nothing_written(files_repo, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(inventory, "ROOT", files_repo.path)
    outs = []
    for name in ("one", "two"):
        out = tmp_path / name
        assert inventory.main(["--only", "files", "--out", str(out)]) == 0
        outs.append(((out / "inventory.json").read_bytes(), (out / "SUMMARY.md").read_bytes()))
    assert outs[0] == outs[1]
    assert json.loads(outs[0][0])["schema"] == inventory.SCHEMA
    assert files_repo.git("status", "--porcelain") == ""
    assert inventory.main(["--only", "files", "--out", str(files_repo.path / "x")]) == 2
    assert not (files_repo.path / "x").exists()
    capsys.readouterr()


def test_known_references_in_this_repository_are_never_candidates():
    """この repo で実際に使われている3つの例が、候補や要調査に落ちない。"""
    if not (ROOT / ".git").exists():
        pytest.skip("git の管理下にない（配布物の中）")
    report = inventory.classify_files(inventory.Git(ROOT))
    got = {item["path"]: item for item in report["items"]}
    assert got["artifacts/demo/visualizer.html"]["verdict"] == "保護"
    assert got["artifacts/demo/visualizer.html"]["used_by_count"] > 0
    assert got["tests/old_layout_nodeids.txt"]["verdict"] == "使用中"
    replay = [i for p, i in got.items() if p.startswith("research/replay-consolidation/")]
    assert replay and all(i["verdict"] in ("使用中", "研究の記録") for i in replay)
    assert any(link["theme"] == "replay-consolidation" for link in report["theme_links"])
    guarded = ("archive/", "artifacts/", "scripts/", "bench/")
    assert all(i["verdict"] == "保護" for p, i in got.items() if p.startswith(guarded))
    assert report["tracked_caches"] == []
