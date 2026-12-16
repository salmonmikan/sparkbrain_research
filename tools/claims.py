"""研究テーマの記録カードと主張(claims)を検査し、索引を作り、追試を記録する道具。

使い方（リポジトリ直下で）:
    python tools/claims.py check                 # カード・主張・追試の形を検査
    python tools/claims.py index                 # research/INDEX.md を作り直す
    python tools/claims.py index --check         # INDEX.md が最新か確かめる（CI用）
    python tools/claims.py show <theme>/<Cnnn>   # 主張と追試の状態を表示
    python tools/claims.py replicate <theme>/<Cnnn> --agent codex --run
    python tools/claims.py replicate <theme>/<Cnnn> --agent codex --value 0.531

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

STATUS_PROPOSED = "提案"
STATUS_CONFIRMED = "確認済み"
STATUS_REFUTED = "反証"


@dataclass
class Replication:
    claim: str
    by: str
    date: str
    value: float
    commit: str
    note: str
    passed: bool = False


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
    replications: list[Replication] = field(default_factory=list)

    @property
    def full_id(self) -> str:
        return f"{self.theme}/{self.id}"

    @property
    def status(self) -> str:
        others = [r for r in self.replications if r.by != self.by]
        if any(not r.passed for r in others):
            return STATUS_REFUTED
        if others:
            return STATUS_CONFIRMED
        return STATUS_PROPOSED


@dataclass
class Theme:
    id: str
    path: Path
    card: dict
    claims: list[Claim]

    @property
    def confidence(self) -> str:
        statuses = [c.status for c in self.claims]
        if not statuses:
            return "主張なし"
        if STATUS_REFUTED in statuses:
            return "反証あり"
        if all(s == STATUS_CONFIRMED for s in statuses):
            return "確認済み"
        if STATUS_CONFIRMED in statuses:
            return "一部確認"
        return "未検証"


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

    claims = _load_claims(path, theme_id, problems)
    return Theme(id=theme_id, path=path, card=card, claims=claims)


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
                problems.add(rep_path, f"追試先 {rep.claim} が claims.toml にありません")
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
    if result:
        result_path = ROOT / result
        if result_path.exists():
            _check_result(result_path, raw.get("metric", ""), problems)
        if command and OUT_PLACEHOLDER not in command:
            problems.add(
                where,
                f"{claim_id}: result を書くときは command の出力先を "
                f"{OUT_PLACEHOLDER} にしてください（追試で元の結果を上書きしないため）",
            )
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
    )


def _parse_replication(raw: dict, where: Path, problems: Problems) -> Replication | None:
    claim = raw.get("claim")
    by = raw.get("by")
    value = _number(raw.get("value"))
    if not isinstance(claim, str) or not CLAIM_ID.match(claim):
        problems.add(where, f"claim '{claim}' は C001 の形にしてください")
        return None
    if by not in AGENTS:
        problems.add(where, f"{claim} の追試: by の '{by}' は登録外です")
        return None
    if value is None:
        problems.add(where, f"{claim} の追試: value は数値にしてください")
        return None
    return Replication(
        claim=claim,
        by=by,
        date=_date_text(raw.get("date", "")),
        value=value,
        commit=str(raw.get("commit", "")),
        note=str(raw.get("note", "")),
    )


def _check_result(path: Path, metric: str, problems: Problems) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        problems.add(path, f"JSON として読めません: {exc}")
        return
    problems.extend(f"{path.relative_to(ROOT)}: {m}" for m in result_problems(data))
    metrics = data.get("metrics") if isinstance(data, dict) else None
    if metric and isinstance(metrics, dict) and metric not in metrics:
        problems.add(path, f"metrics に '{metric}' がありません")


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


def render_index(themes: list[Theme]) -> str:
    lines = [
        "# 研究テーマの索引",
        "",
        "このファイルは `python tools/claims.py index` が作ります。手で直さないでください。",
        "",
        "| テーマ | 問い | 担当 | 進み具合 | 確かさ | 主張 | 最終更新 |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in themes:
        c = t.card
        counts = {s: 0 for s in (STATUS_PROPOSED, STATUS_CONFIRMED, STATUS_REFUTED)}
        for claim in t.claims:
            counts[claim.status] += 1
        claim_text = (
            f"{len(t.claims)}件（確認{counts[STATUS_CONFIRMED]}・反証{counts[STATUS_REFUTED]}）"
            if t.claims
            else "なし"
        )
        cells = [
            f"[{c.get('title', t.id)}]({t.id}/CARD.md)",
            str(c.get("question", "")).replace("|", "／").replace("\n", " "),
            ", ".join(c.get("agents", [])),
            str(c.get("stage", "")),
            t.confidence,
            claim_text,
            _date_text(c.get("updated", "")),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## 主張の一覧", ""]
    claims = [claim for t in themes for claim in t.claims]
    if not claims:
        lines.append("まだありません。")
    else:
        lines += ["| ID | 主張 | 出した人 | 値 | 状態 | 追試 |", "|---|---|---|---|---|---|"]
        for claim in claims:
            reps = (
                ", ".join(f"{r.by}:{'○' if r.passed else '×'}" for r in claim.replications) or "—"
            )
            statement = claim.statement.replace("|", "／").replace("\n", " ")
            lines.append(
                f"| {claim.full_id} | {statement} | {claim.by} | "
                f"{claim.metric}={claim.value:g}±{claim.tolerance:g} | {claim.status} | {reps} |"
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
    claim = _find_claim(load_all(problems), args.claim)
    print(f"{claim.full_id}  [{claim.status}]  by {claim.by} ({claim.date})")
    print(f"  {claim.statement}")
    print(f"  物差し: {claim.metric} = {claim.value:g} ± {claim.tolerance:g}")
    if claim.command:
        print(f"  再現コマンド: {claim.command}")
    if claim.result:
        print(f"  結果ファイル: {claim.result}")
    for rep in claim.replications:
        mark = "再現" if rep.passed else "不再現"
        own = "（本人の追試なので判定に数えません）" if rep.by == claim.by else ""
        print(f"  追試 {rep.date} {rep.by}: {rep.value:g} → {mark}{own} {rep.note}")
    return 0


def cmd_replicate(args: argparse.Namespace) -> int:
    if args.agent not in AGENTS:
        raise SystemExit(f"--agent は {', '.join(AGENTS)} のどれかにしてください")
    problems = Problems()
    themes = load_all(problems)
    claim = _find_claim(themes, args.claim)
    if args.value is not None:
        value = float(args.value)
        if not math.isfinite(value):
            raise SystemExit("--value には有限の数値を渡してください")
    else:
        if not claim.command or not claim.result:
            raise SystemExit(
                "この主張には command と result がないので --value で値を渡してください"
            )
        if OUT_PLACEHOLDER not in claim.command:
            raise SystemExit(
                f"command に {OUT_PLACEHOLDER} がないので、元の結果を上書きせずに実行できません。"
                "--value で値を渡してください"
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
        if not result_path.exists():
            raise SystemExit(f"結果ファイルがありません: {result_path.relative_to(ROOT)}")
        data = json.loads(result_path.read_text(encoding="utf-8"))
        bad = result_problems(data)
        if bad:
            raise SystemExit("結果ファイルの形が違います: " + " / ".join(bad))
        value = _number(data["metrics"].get(claim.metric))
        if value is None:
            raise SystemExit(f"結果ファイルの {claim.metric} が有限の数値ではありません")
        print(f"追試の結果: {result_path.relative_to(ROOT)}")
    passed = abs(value - claim.value) <= claim.tolerance
    rep_path = RESEARCH / claim.theme / "replications.toml"
    block = (
        "\n[[replication]]\n"
        f"claim = {_toml_string(claim.id)}\n"
        f"by = {_toml_string(args.agent)}\n"
        f"date = {dt.date.today().isoformat()}\n"
        f"value = {value!r}\n"
        f"commit = {_toml_string(_git_head())}\n"
        f"note = {_toml_string(args.note or '')}\n"
    )
    with rep_path.open("a", encoding="utf-8") as handle:
        handle.write(block)
    verdict = "再現" if passed else "不再現"
    print(f"{claim.full_id}: {value:g}（主張 {claim.value:g}±{claim.tolerance:g}）→ {verdict}")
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
    rep = sub.add_parser("replicate")
    rep.add_argument("claim")
    rep.add_argument("--agent", required=True)
    group = rep.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true", help="主張の command を実行して値を取る")
    group.add_argument("--value", type=float, help="自分で測った値を渡す")
    rep.add_argument("--note", default="")
    rep.set_defaults(func=cmd_replicate)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
