"""研究テーマの記録カードと主張(claims)を検査し、索引を作り、再計算を記録する道具。

使い方（リポジトリ直下で）:
    python tools/claims.py check                 # カード・主張・再計算の記録の形を検査
    python tools/claims.py index                 # research/INDEX.md を作り直す
    python tools/claims.py index --check         # INDEX.md が最新か確かめる（CI用）
    python tools/claims.py show <theme>/<Cnnn>   # 主張の3つの軸と再計算の記録を表示
    python tools/claims.py recompute <theme>/<Cnnn> --agent claude-duet --run
    python tools/claims.py recompute <theme>/<Cnnn> --agent claude-duet --result <result.json>
    python tools/claims.py recompute <theme>/<Cnnn> --agent claude-duet --value 0.531

主張は3つの軸で別々に表示する。どれか1つから他を推し量らない。
    実験の結論          基準達成 / 未達 / 保留 / 探索 / 未分類（保存した判定出力から読む）
    記録と再計算        再計算一致 / 不一致 / 記録あり / 未実行（結果ファイルと再計算の記録から）
    製品コードへの反映  研究限定 / PR中 / mainで任意 / mainで標準 / 不明（テーマのカードから）

誰が出したか・誰が再計算したかは履歴として残すが、判定には使わない（本人の再計算も数える）。
2026-12-17 から使っていた「本人以外の追試で 提案 / 確認済み / 反証」は旧判定として `show` に残し、
旧判定で反証だったものは索引の「注意」に出す。`replicate` は `recompute` の古い名前として残す。

標準ライブラリだけで動く（Python 3.11+）。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research"
INDEX_PATH = RESEARCH / "INDEX.md"

AGENTS = (
    "codex",
    "claude",
    "claude-duet",
    "orca",
    "chatgpt",
    "chatgpt-dots",
    "muse",
    "yuki",
)
STAGES = ("構想", "実験中", "まとめ中", "休止", "終了")
THEME_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
CLAIM_ID = re.compile(r"^C\d{3,}$")
RESULT_SCHEMA = "sparkbrain-result/1"
OUT_PLACEHOLDER = "{out}"

# 軸1: 実験の結論
CONCLUSION_MET = "基準達成"
CONCLUSION_MISSED = "未達"
CONCLUSION_HELD = "保留"
CONCLUSION_EXPLORE = "探索"
CONCLUSION_UNSORTED = "未分類"
CONCLUSIONS = (
    CONCLUSION_MET,
    CONCLUSION_MISSED,
    CONCLUSION_HELD,
    CONCLUSION_EXPLORE,
    CONCLUSION_UNSORTED,
)

# 軸2: 記録と再計算
RECORD_MATCH = "再計算一致"
RECORD_MISMATCH = "不一致"
RECORD_KEPT = "記録あり"
RECORD_NONE = "未実行"
RECORDS = (RECORD_MATCH, RECORD_MISMATCH, RECORD_KEPT, RECORD_NONE)

# 軸3: 製品コード（src/）への反映。テーマのカードの runtime。根拠がなければ不明
RUNTIME_RESEARCH_ONLY = "研究限定"
RUNTIME_IN_PR = "PR中"
RUNTIME_OPTIONAL = "mainで任意"
RUNTIME_DEFAULT = "mainで標準"
RUNTIME_UNKNOWN = "不明"
RUNTIME_STATES = (
    RUNTIME_RESEARCH_ONLY,
    RUNTIME_IN_PR,
    RUNTIME_OPTIONAL,
    RUNTIME_DEFAULT,
    RUNTIME_UNKNOWN,
)

# 再計算の記録の種類
KIND_RERUN = "再実行"  # 主張の command をもう一度走らせた
KIND_RECOMPUTED = "再計算"  # 保存したデータから数え直した結果ファイルを読んだ
KIND_TYPED = "手入力"  # 値だけを渡した（一致には数えない。幅の外なら不一致にはなる）
KIND_OLD = "旧記録"  # kind のない記録（2026-12 までの追試）
KINDS = (KIND_RERUN, KIND_RECOMPUTED, KIND_TYPED, KIND_OLD)

# 旧判定（2026-12-17〜。本人以外の追試だけを数えた）。履歴として残し、集計には使わない
LEGACY_PROPOSED = "提案"
LEGACY_CONFIRMED = "確認済み"
LEGACY_REFUTED = "反証"

HELD_WORDS = (None, CONCLUSION_HELD)


@dataclass
class Replication:
    claim: str
    by: str
    date: str
    value: float
    commit: str
    note: str
    kind: str = KIND_OLD
    passed: bool = False

    @property
    def counts_as_match(self) -> bool:
        """値だけを手で渡した記録は、幅に入っていても「再計算一致」には数えない。"""
        return self.passed and self.kind != KIND_TYPED


@dataclass
class Claim:
    theme: str
    id: str
    by: str
    date: str
    statement: str
    metric: str
    value: float
    tolerance: float
    command: str
    result: str
    plan: str = ""
    judged: str = ""
    line: str = ""
    conclusion: str = CONCLUSION_UNSORTED
    recorded: float | None = None  # 結果ファイルにある、この物差しの値
    replications: list[Replication] = field(default_factory=list)

    @property
    def full_id(self) -> str:
        return f"{self.theme}/{self.id}"

    @property
    def record(self) -> str:
        """軸2。誰が再計算したかは見ない。数字だけで決まる。"""
        if any(not r.passed for r in self.replications):
            return RECORD_MISMATCH
        if self.recorded is not None and abs(self.recorded - self.value) > self.tolerance:
            return RECORD_MISMATCH
        if any(r.counts_as_match for r in self.replications):
            return RECORD_MATCH
        if self.recorded is not None:
            return RECORD_KEPT
        return RECORD_NONE

    @property
    def legacy_status(self) -> str:
        """旧判定。kind のない古い記録のうち、本人以外のものだけを数える。集計には使わない。"""
        others = [r for r in self.replications if r.kind == KIND_OLD and r.by != self.by]
        if any(not r.passed for r in others):
            return LEGACY_REFUTED
        if others:
            return LEGACY_CONFIRMED
        return LEGACY_PROPOSED

    @property
    def warning(self) -> str:
        return "旧判定で反証" if self.legacy_status == LEGACY_REFUTED else ""


@dataclass
class Theme:
    id: str
    path: Path
    card: dict
    claims: list[Claim]

    @property
    def runtime(self) -> str:
        """軸3。カードに根拠つきで書いていなければ不明。主張の結論からは推し量らない。"""
        return _runtime_state(self.card)[0]


class Problems(list):
    def add(self, where: Path | str, message: str) -> None:
        where_text = where if isinstance(where, str) else str(where.relative_to(ROOT))
        self.append(f"{where_text}: {message}")


def _front_matter(text: str) -> tuple[str | None, str]:
    if not text.startswith("+++\n"):
        return None, text
    end = text.find("\n+++", 4)
    if end < 0:
        return None, text
    return text[4:end], text[end + 4 :]


def _date_text(value: object) -> str:
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(float(value)):
        return None
    return float(value)


def _load_toml(path: Path, problems: Problems) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        problems.add(path, f"TOMLとして読めません: {exc}")
        return {}


def load_theme(path: Path, problems: Problems) -> Theme | None:
    card_path = path / "CARD.md"
    if not card_path.exists():
        problems.add(path, "CARD.md がありません")
        return None
    front, _ = _front_matter(card_path.read_text(encoding="utf-8"))
    if front is None:
        problems.add(card_path, "先頭に +++ で囲んだ TOML の項目がありません")
        return None
    try:
        card = tomllib.loads(front)
    except tomllib.TOMLDecodeError as exc:
        problems.add(card_path, f"項目が TOML として読めません: {exc}")
        return None

    theme_id = path.name
    if card.get("id") != theme_id:
        problems.add(card_path, f"id はフォルダ名と同じ '{theme_id}' にしてください")
    for key in ("title", "question"):
        if not isinstance(card.get(key), str) or not card[key].strip():
            problems.add(card_path, f"{key} を書いてください")
    agents = card.get("agents")
    if not isinstance(agents, list) or not agents:
        problems.add(card_path, "agents に担当エージェントを1つ以上書いてください")
    else:
        for agent in agents:
            if agent not in AGENTS:
                problems.add(card_path, f"agents の '{agent}' は登録外です（{', '.join(AGENTS)}）")
    if card.get("stage") not in STAGES:
        problems.add(card_path, f"stage は {' / '.join(STAGES)} のどれかにしてください")
    if "updated" not in card:
        problems.add(card_path, "updated（最終更新日）を書いてください")
    _check_runtime(card, card_path, problems)

    claims = _load_claims(path, theme_id, problems)
    return Theme(id=theme_id, path=path, card=card, claims=claims)


def _runtime_state(card: dict) -> tuple[str, list[str]]:
    """カードの runtime を読む。表示してよい状態と、直してほしい点を返す。

    main にあると書くなら、根拠のファイルが要る。根拠がない・見つからないときは、
    検査で知らせたうえで「不明」と表示する（show や索引が、根拠のない搭載を出さないように）。
    """
    if "runtime" not in card:
        return RUNTIME_UNKNOWN, []
    state = card["runtime"]
    if state not in RUNTIME_STATES:
        return RUNTIME_UNKNOWN, [f"runtime は {' / '.join(RUNTIME_STATES)} のどれかにしてください"]
    if state not in (RUNTIME_OPTIONAL, RUNTIME_DEFAULT):
        return state, []
    evidence = card.get("runtime_evidence")
    if (
        not isinstance(evidence, list)
        or not evidence
        or not all(isinstance(item, str) and item for item in evidence)
    ):
        message = (
            f"runtime を「{state}」と書くときは、runtime_evidence に根拠になる main のファイル"
            "（テストや設定）を1つ以上書いてください。根拠がなければ「不明」にします"
        )
        return RUNTIME_UNKNOWN, [message]
    missing = [item for item in evidence if not (ROOT / item).exists()]
    if missing:
        return RUNTIME_UNKNOWN, [f"runtime_evidence の '{item}' がありません" for item in missing]
    return state, []


def _check_runtime(card: dict, card_path: Path, problems: Problems) -> None:
    """runtime は書かなくてよい（不明になる）。直してほしい点があれば知らせる。"""
    for message in _runtime_state(card)[1]:
        problems.add(card_path, message)


def _load_claims(path: Path, theme_id: str, problems: Problems) -> list[Claim]:
    claims_path = path / "claims.toml"
    claims: list[Claim] = []
    if claims_path.exists():
        data = _load_toml(claims_path, problems)
        seen: set[str] = set()
        for raw in data.get("claim", []):
            claim = _parse_claim(raw, theme_id, claims_path, problems)
            if claim is None:
                continue
            if claim.id in seen:
                problems.add(claims_path, f"{claim.id} が重複しています")
                continue
            seen.add(claim.id)
            claims.append(claim)

    by_id = {c.id: c for c in claims}
    rep_path = path / "replications.toml"
    if rep_path.exists():
        data = _load_toml(rep_path, problems)
        for raw in data.get("replication", []):
            rep = _parse_replication(raw, rep_path, problems)
            if rep is None:
                continue
            claim = by_id.get(rep.claim)
            if claim is None:
                problems.add(rep_path, f"再計算の先 {rep.claim} が claims.toml にありません")
                continue
            rep.passed = abs(rep.value - claim.value) <= claim.tolerance
            claim.replications.append(rep)
    return claims


def _parse_claim(raw: dict, theme_id: str, where: Path, problems: Problems) -> Claim | None:
    claim_id = raw.get("id")
    if not isinstance(claim_id, str) or not CLAIM_ID.match(claim_id):
        problems.add(where, f"主張の id '{claim_id}' は C001 の形にしてください")
        return None
    ok = True
    by = raw.get("by")
    if by not in AGENTS:
        problems.add(where, f"{claim_id}: by の '{by}' は登録外です")
        ok = False
    for key in ("statement", "metric"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            problems.add(where, f"{claim_id}: {key} を書いてください")
            ok = False
    value = _number(raw.get("value"))
    tolerance = _number(raw.get("tolerance"))
    if value is None:
        problems.add(where, f"{claim_id}: value は数値にしてください")
        ok = False
    if tolerance is None or tolerance < 0:
        problems.add(where, f"{claim_id}: tolerance は0以上の数値にしてください")
        ok = False
    if "date" not in raw:
        problems.add(where, f"{claim_id}: date を書いてください")
        ok = False
    result = raw.get("result", "")
    command = raw.get("command", "")
    recorded = None
    if result:
        result_path = ROOT / result
        if result_path.exists():
            recorded = _check_result(result_path, raw.get("metric", ""), problems)
        if command and OUT_PLACEHOLDER not in command:
            problems.add(
                where,
                f"{claim_id}: result を書くときは command の出力先を "
                f"{OUT_PLACEHOLDER} にしてください（再実行で元の結果を上書きしないため）",
            )
            ok = False
    conclusion = _conclusion(raw, claim_id, recorded, where, problems)
    if conclusion is None:
        ok = False
    if not ok:
        return None
    return Claim(
        theme=theme_id,
        id=claim_id,
        by=by,
        date=_date_text(raw["date"]),
        statement=raw["statement"].strip(),
        metric=raw["metric"],
        value=value,
        tolerance=tolerance,
        command=command,
        result=result,
        plan=raw.get("plan", ""),
        judged=raw.get("judged", ""),
        line=raw.get("line", ""),
        conclusion=conclusion,
        recorded=recorded,
    )


def _conclusion(
    raw: dict, claim_id: str, recorded: float | None, where: Path, problems: Problems
) -> str | None:
    """軸1。走らせる前の計画（plan）と、保存した判定出力（judged の line）がそろうときだけ
    基準達成／未達／保留を出す。数字と幅だけの主張からは作らない。"""
    wants_line = [key for key in ("plan", "judged", "line") if raw.get(key)]
    explore = raw.get("explore", False)
    if not isinstance(explore, bool):
        problems.add(where, f"{claim_id}: explore は true か false にしてください")
        return None
    if explore and wants_line:
        problems.add(
            where,
            f"{claim_id}: explore = true（線を決めずに試した）と plan / judged / line は"
            "同時に書けません",
        )
        return None
    if explore:
        return CONCLUSION_EXPLORE
    if not wants_line:
        return CONCLUSION_UNSORTED
    if len(wants_line) < 3 or not all(isinstance(raw[key], str) for key in wants_line):
        problems.add(
            where,
            f"{claim_id}: 結論を出すには plan（走らせる前に線を書いた計画）・judged（判定出力の"
            " JSON）・line（その中の線の名前）の3つを書いてください",
        )
        return None
    if recorded is None:
        problems.add(
            where,
            f"{claim_id}: 結論を出すには、この物差しの値が入った結果ファイル（result）が要ります",
        )
        return None
    if not (ROOT / raw["plan"]).is_file():
        problems.add(where, f"{claim_id}: plan の '{raw['plan']}' がありません")
        return None
    judged_path = ROOT / raw["judged"]
    if not judged_path.is_file():
        problems.add(where, f"{claim_id}: judged の '{raw['judged']}' がありません")
        return None
    try:
        node = json.loads(judged_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        problems.add(judged_path, f"JSON として読めません: {exc}")
        return None
    for part in raw["line"].split("."):
        if not isinstance(node, dict) or part not in node:
            problems.add(where, f"{claim_id}: judged に線 '{raw['line']}' がありません")
            return None
        node = node[part]
    if node is True:
        return CONCLUSION_MET
    if node is False:
        return CONCLUSION_MISSED
    if node in HELD_WORDS:
        return CONCLUSION_HELD
    problems.add(
        where,
        f"{claim_id}: judged の線 '{raw['line']}' は true / false / null（保留）にしてください",
    )
    return None


def _parse_replication(raw: dict, where: Path, problems: Problems) -> Replication | None:
    claim = raw.get("claim")
    by = raw.get("by")
    value = _number(raw.get("value"))
    if not isinstance(claim, str) or not CLAIM_ID.match(claim):
        problems.add(where, f"claim '{claim}' は C001 の形にしてください")
        return None
    if by not in AGENTS:
        problems.add(where, f"{claim} の再計算: by の '{by}' は登録外です")
        return None
    if value is None:
        problems.add(where, f"{claim} の再計算: value は数値にしてください")
        return None
    kind = raw.get("kind", KIND_OLD)
    if kind not in KINDS:
        problems.add(where, f"{claim} の再計算: kind は {' / '.join(KINDS)} のどれかにしてください")
        return None
    return Replication(
        claim=claim,
        by=by,
        date=_date_text(raw.get("date", "")),
        value=value,
        commit=str(raw.get("commit", "")),
        note=str(raw.get("note", "")),
        kind=kind,
    )


def _check_result(path: Path, metric: str, problems: Problems) -> float | None:
    """結果ファイルの形を確かめ、この物差しの値があれば返す。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        problems.add(path, f"JSON として読めません: {exc}")
        return None
    problems.extend(f"{path.relative_to(ROOT)}: {m}" for m in result_problems(data))
    metrics = data.get("metrics") if isinstance(data, dict) else None
    if not metric or not isinstance(metrics, dict):
        return None
    if metric not in metrics:
        problems.add(path, f"metrics に '{metric}' がありません")
        return None
    return _number(metrics[metric])


def result_problems(data: object) -> list[str]:
    """bench/schema/result.schema.json の必須部分を標準ライブラリだけで確かめる。"""
    if not isinstance(data, dict):
        return ["結果はJSONオブジェクトにしてください"]
    found = []
    if data.get("schema") != RESULT_SCHEMA:
        found.append(f"schema は '{RESULT_SCHEMA}' にしてください")
    for key in ("theme", "agent", "command", "commit"):
        if not isinstance(data.get(key), str) or not data[key]:
            found.append(f"{key} を書いてください")
    if data.get("agent") not in AGENTS:
        found.append(f"agent の '{data.get('agent')}' は登録外です")
    seeds = data.get("seeds")
    if not isinstance(seeds, list) or not all(isinstance(s, int) for s in seeds):
        found.append("seeds は整数のリストにしてください")
    metrics = data.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        found.append("metrics に数値を1つ以上入れてください")
    elif any(_number(v) is None for v in metrics.values()):
        found.append("metrics の値はすべて有限の数値にしてください")
    raw = data.get("raw")
    if not isinstance(raw, list) or not raw:
        found.append("raw に生データ（エピソードごとの出力）の置き場所を書いてください")
    return found


def load_all(problems: Problems) -> list[Theme]:
    themes = []
    if not RESEARCH.exists():
        return themes
    for path in sorted(p for p in RESEARCH.iterdir() if p.is_dir()):
        if path.name.startswith(("_", ".")):
            continue
        if not THEME_ID.match(path.name):
            problems.add(path, "フォルダ名は英小文字・数字・ハイフンにしてください")
            continue
        theme = load_theme(path, problems)
        if theme is not None:
            themes.append(theme)
    return themes


def _tally(values: list[str], order: tuple[str, ...]) -> str:
    """0 件の状態は書かない。例: 「基準達成 3・未分類 10」"""
    return "・".join(f"{name} {values.count(name)}" for name in order if name in values) or "—"


def render_index(themes: list[Theme]) -> str:
    claims = [claim for t in themes for claim in t.claims]
    conclusions = [c.conclusion for c in claims]
    records = [c.record for c in claims]
    lines = [
        "# 研究テーマの索引",
        "",
        "このファイルは `python tools/claims.py index` が作ります。手で直さないでください。",
        "",
        "3つの軸は別々に読みます。どれか1つから他を推し量りません"
        "（読み方は [README.md](README.md)）。",
        "",
        f"- **実験の結論**（主張 {len(claims)} 件）: {_tally(conclusions, CONCLUSIONS)}",
        f"- **記録と再計算**（主張 {len(claims)} 件）: {_tally(records, RECORDS)}",
        "- **製品コードへの反映**: テーマごとの欄。カードに根拠つきで書いていなければ「不明」",
        "",
        "| テーマ | 問い | 担当 | 進み具合 | 実験の結論 | 記録と再計算 | 製品コードへの反映 "
        "| 主張 | 最終更新 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in themes:
        c = t.card
        warned = sum(1 for claim in t.claims if claim.warning)
        claim_text = f"{len(t.claims)}件" if t.claims else "なし"
        if warned:
            claim_text += f"（旧判定で反証 {warned}）"
        cells = [
            f"[{c.get('title', t.id)}]({t.id}/CARD.md)",
            str(c.get("question", "")).replace("|", "／").replace("\n", " "),
            ", ".join(c.get("agents", [])),
            str(c.get("stage", "")),
            _tally([claim.conclusion for claim in t.claims], CONCLUSIONS),
            _tally([claim.record for claim in t.claims], RECORDS),
            t.runtime,
            claim_text,
            _date_text(c.get("updated", "")),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 主張の一覧", ""]
    if not claims:
        lines.append("まだありません。")
    else:
        lines += [
            "| ID | 主張 | 出した人 | 値 | 実験の結論 | 記録と再計算 | 再計算の記録 | 注意 |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for claim in claims:
            reps = (
                ", ".join(f"{r.by}:{r.kind}{'○' if r.passed else '×'}" for r in claim.replications)
                or "—"
            )
            statement = claim.statement.replace("|", "／").replace("\n", " ")
            lines.append(
                f"| {claim.full_id} | {statement} | {claim.by} | "
                f"{claim.metric}={claim.value:g}±{claim.tolerance:g} | {claim.conclusion} | "
                f"{claim.record} | {reps} | {claim.warning} |"
            )
    return "\n".join(lines) + "\n"


def _find_claim(themes: list[Theme], full_id: str) -> Claim:
    for theme in themes:
        for claim in theme.claims:
            if claim.full_id == full_id:
                return claim
    raise SystemExit(f"{full_id} が見つかりません")


def _git_head() -> str:
    out = subprocess.run(
        ["git", "rev-parse", "--short=12", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip() or "unknown"


def _toml_string(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def cmd_check(_: argparse.Namespace) -> int:
    problems = Problems()
    themes = load_all(problems)
    for message in problems:
        print(message)
    if problems:
        print(f"{len(problems)} 件の問題があります", file=sys.stderr)
        return 1
    print(f"OK: テーマ {len(themes)} 件、主張 {sum(len(t.claims) for t in themes)} 件")
    return 0


def cmd_index(args: argparse.Namespace) -> int:
    problems = Problems()
    themes = load_all(problems)
    if problems:
        for message in problems:
            print(message)
        return 1
    text = render_index(themes)
    if args.check:
        current = INDEX_PATH.read_text(encoding="utf-8") if INDEX_PATH.exists() else ""
        if current != text:
            print("research/INDEX.md が古いです。python tools/claims.py index を実行してください")
            return 1
        print("OK: INDEX.md は最新です")
        return 0
    INDEX_PATH.write_text(text, encoding="utf-8")
    print(f"書きました: {INDEX_PATH.relative_to(ROOT)}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    problems = Problems()
    themes = load_all(problems)
    claim = _find_claim(themes, args.claim)
    theme = next(t for t in themes if t.id == claim.theme)
    print(f"{claim.full_id}  by {claim.by} ({claim.date})")
    print(f"  {claim.statement}")
    print(f"  物差し: {claim.metric} = {claim.value:g} ± {claim.tolerance:g}")
    print(f"  実験の結論: {claim.conclusion}")
    if claim.line:
        print(f"    線: {claim.line}（判定出力 {claim.judged}、計画 {claim.plan}）")
    print(f"  記録と再計算: {claim.record}")
    if claim.recorded is not None:
        print(f"    結果ファイルの値: {claim.recorded:g}（{claim.result}）")
    elif claim.result:
        print(f"    結果ファイル: {claim.result}（この物差しの値は読めません）")
    print(f"  製品コードへの反映（テーマ {theme.id}）: {theme.runtime}")
    if claim.command:
        print(f"  再現コマンド: {claim.command}")
    for rep in claim.replications:
        mark = "幅の中" if rep.passed else "幅の外"
        typed = "（値だけの記録なので一致には数えません）" if rep.kind == KIND_TYPED else ""
        print(
            f"  {rep.kind} {rep.date} {rep.by} @{rep.commit or '?'}: "
            f"{rep.value:g} → {mark}{typed} {rep.note}".rstrip()
        )
    print(
        f"  旧判定（本人以外の追試だけを数えた 2026-12 までの決まり。いまは集計に使いません）: "
        f"{claim.legacy_status}"
    )
    return 0


def _value_from_result(path: Path, metric: str) -> float:
    if not path.exists():
        raise SystemExit(f"結果ファイルがありません: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    bad = result_problems(data)
    if bad:
        raise SystemExit("結果ファイルの形が違います: " + " / ".join(bad))
    value = _number(data["metrics"].get(metric))
    if value is None:
        raise SystemExit(f"結果ファイルの {metric} が有限の数値ではありません")
    return value


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def cmd_recompute(args: argparse.Namespace) -> int:
    """再計算を1件記録する。本人でも他の人でもよい。誰がやったかは判定に使わない。"""
    if args.agent not in AGENTS:
        raise SystemExit(f"--agent は {', '.join(AGENTS)} のどれかにしてください")
    problems = Problems()
    themes = load_all(problems)
    claim = _find_claim(themes, args.claim)
    note = args.note or ""
    if args.value is not None:
        kind = KIND_TYPED
        value = float(args.value)
        if not math.isfinite(value):
            raise SystemExit("--value には有限の数値を渡してください")
    elif args.result is not None:
        kind = KIND_RECOMPUTED
        result_path = Path(args.result)
        if not result_path.is_absolute():
            result_path = ROOT / result_path
        value = _value_from_result(result_path, claim.metric)
        note = f"{_shown(result_path)} から読んだ値。{note}".rstrip()
    else:
        kind = KIND_RERUN
        if not claim.command or not claim.result:
            raise SystemExit(
                "この主張には command と result がないので --result か --value で値を渡してください"
            )
        if OUT_PLACEHOLDER not in claim.command:
            raise SystemExit(
                f"command に {OUT_PLACEHOLDER} がないので、元の結果を上書きせずに実行できません。"
                "--result か --value で値を渡してください"
            )
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        out_dir = (
            RESEARCH / claim.theme / "results" / "replications" / f"{claim.id}-{args.agent}-{stamp}"
        )
        out_dir.mkdir(parents=True, exist_ok=False)
        command = claim.command.replace(OUT_PLACEHOLDER, str(out_dir.relative_to(ROOT)))
        print(f"実行: {command}")
        done = subprocess.run(command, cwd=ROOT, shell=True, check=False)
        if done.returncode != 0:
            raise SystemExit(f"コマンドが終了コード {done.returncode} で失敗しました")
        result_path = out_dir / Path(claim.result).name
        value = _value_from_result(result_path, claim.metric)
        print(f"再実行の結果: {result_path.relative_to(ROOT)}")
    passed = abs(value - claim.value) <= claim.tolerance
    rep_path = RESEARCH / claim.theme / "replications.toml"
    block = (
        "\n[[replication]]\n"
        f"claim = {_toml_string(claim.id)}\n"
        f"by = {_toml_string(args.agent)}\n"
        f"kind = {_toml_string(kind)}\n"
        f"date = {dt.date.today().isoformat()}\n"
        f"at = {_toml_string(dt.datetime.now().astimezone().isoformat(timespec='seconds'))}\n"
        f"value = {value!r}\n"
        f"commit = {_toml_string(_git_head())}\n"
        f"note = {_toml_string(note)}\n"
    )
    with rep_path.open("a", encoding="utf-8") as handle:
        handle.write(block)
    verdict = "幅の中" if passed else "幅の外"
    print(f"{claim.full_id}: {value:g}（主張 {claim.value:g}±{claim.tolerance:g}）→ {verdict}")
    if kind == KIND_TYPED and passed:
        print("値だけの記録なので「再計算一致」には数えません（--run か --result なら数えます）。")
    print(f"記録しました: {rep_path.relative_to(ROOT)}。INDEX も作り直してください。")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check").set_defaults(func=cmd_check)
    index = sub.add_parser("index")
    index.add_argument("--check", action="store_true")
    index.set_defaults(func=cmd_index)
    show = sub.add_parser("show")
    show.add_argument("claim")
    show.set_defaults(func=cmd_show)
    # replicate は recompute の古い名前（2026-12 までの呼び方）
    for name in ("recompute", "replicate"):
        rep = sub.add_parser(name)
        rep.add_argument("claim")
        rep.add_argument("--agent", required=True, help="記録に残す名前（判定には使わない）")
        group = rep.add_mutually_exclusive_group(required=True)
        group.add_argument("--run", action="store_true", help="主張の command をもう一度走らせる")
        group.add_argument("--result", help="保存したデータから数え直した結果ファイル（JSON）")
        group.add_argument("--value", type=float, help="値だけを渡す（一致には数えない）")
        rep.add_argument("--note", default="", help="どの範囲を確かめたか")
        rep.set_defaults(func=cmd_recompute)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
