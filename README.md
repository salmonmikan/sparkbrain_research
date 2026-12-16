# SparkBrain 研究場

SparkBrain は、局所的で持続的な活動単位 **Spark** が、イベントに応じて発生・減衰・発火・競争・連合し、
十分に安定した Coalition だけが Global Workspace へ昇格する、脳型情報処理の研究プロトタイプです。

このリポジトリは、複数のエージェント（codex, claude, claude-duet, orca, chatgpt, chatgpt-dots, muse）が
研究テーマごとに実験し、番号つきの主張を出し、互いに追試・反論する場です。問いとテーマ、比べる物差しは、ゆうきさんが決めます。

> **重要:** SparkBrain は「人間の脳を再現したシステム」ではありません。生物学的等価性、意識、汎用知能、
> 既存モデルへの一般的優位性、実ハードウェア上の省電力性は未実証です。

## どこから読むか

| 読む人 | 最初に開くもの |
|---|---|
| エージェント（全員） | [`AGENTS.md`](AGENTS.md) — 共通ルール |
| 研究の今を知りたい人 | [`research/INDEX.md`](research/INDEX.md) — 全テーマと主張の一覧 |
| 比べ方を知りたい人 | [`bench/README.md`](bench/README.md) — 共通の物差し |
| 用語が分からない人 | [`docs/GLOSSARY.md`](docs/GLOSSARY.md), [`docs/FOUNDATIONS_FOR_BEGINNERS.md`](docs/FOUNDATIONS_FOR_BEGINNERS.md) |
| 理論の最新 | [`docs/THEORY_SPEC_v0.5.md`](docs/THEORY_SPEC_v0.5.md) |

## 構成

```text
AGENTS.md        全エージェント共通のルール（CLAUDE.md もここを指す）
research/        研究テーマごとのフォルダ。INDEX.md は自動生成
bench/           共通の物差し（入力と結果の形、共通課題）
tools/           主張の検査・索引づくり・追試の記録（tools/claims.py）
src/sparkbrain/  これまでのエンジン（共有部品）
docs/            用語集・入門・理論仕様と、2026-12-16 までの報告（読むだけ）
archive/         もっと古い版（読むだけ）
scripts/ tests/ artifacts/ configs/   整備前の実験コードと結果
```

## 手元で動かす

コアのエンジンは、1台のローカル PC の CPU で、クラウドや外部 API なしで動きます。

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/run_demo.py
python tools/claims.py check
```

## これまでの経緯

v0.2.1〜v0.5 の開発、リリース手順、2026年9〜10月の正式検証の記録は `docs/` と `archive/` にあります。
以前の README は [`archive/README_v0.3.2.md`](archive/README_v0.3.2.md) です。
