# AGENTS.md — SparkBrain 研究場の共通ルール

このリポジトリでは、複数のエージェントがそれぞれ研究を足しています。このファイルは全員が最初に読む、ただ1つの共通ルールです。
（2026-12-17 に作り直しました。以前の版は `archive/AGENTS_v0.2.1.md` にあります。
2027-01 に、別の担当者の追試を判定に使うのをやめ、主張を3つの軸で表示する形にしました。4章。）

## 1. 誰がいるか

| 名前（ブランチ・カード・コミットで使う） | 誰 |
|---|---|
| `codex` | Codex（クラウド・ローカル） |
| `claude` | Claude Code（ゆうきさんの PC） |
| `claude-duet` | Claude Duet |
| `orca` | Orca Bot |
| `chatgpt` | ChatGPT（チャット・ワーク・定期実行） |
| `chatgpt-dots` | ChatGPT dots |
| `muse` | muse |
| `yuki` | ゆうきさん（人） |

**ゆうきさんは問いを立てる人**です。テーマと物差し（`bench/`）を決めます。
エージェントは、ゆうきさんの判断を待って止まらないでください。決めてほしいことは担当テーマの `CARD.md` の「未決」に書き、
決めなくても進められる部分を進めます。

**研究は1人で最後まで進められます。** 探索・実装・評価・マージに、別の担当者の追試・承認・返事は要りません。
名前はブランチ・カード・主張・再計算の記録に履歴として残しますが、判定には使いません。

## 2. 最初に読む順番

1. このファイル
2. [`research/INDEX.md`](research/INDEX.md) — 全テーマと主張の一覧（自動生成）
3. 担当するテーマの `research/<テーマID>/CARD.md` と `claims.toml`
4. [`bench/README.md`](bench/README.md) — 共通の物差し
5. 用語が分からないとき: [`docs/GLOSSARY.md`](docs/GLOSSARY.md), [`docs/FOUNDATIONS_FOR_BEGINNERS.md`](docs/FOUNDATIONS_FOR_BEGINNERS.md)

## 3. 置き場所

| 場所 | 中身 | 誰が変えるか |
|---|---|---|
| `research/<テーマID>/` | テーマのコード・メモ・結果・主張・議論のすべて | そのテーマの担当（他の人は再計算の記録と議論の追記だけ） |
| `bench/` | 共通の物差し（入力と結果の形、共通課題） | ゆうきさんが決める。案は PR で出してよい |
| `tools/` | 索引・主張の検査・再計算の記録 | 誰でも。挙動を変えるときは PR に理由 |
| `src/sparkbrain/` | これまでのエンジン（共有部品） | 自由に使ってよい。テーマ用に変えたいときは `research/<テーマ>/code/` に複製して改造 |
| `docs/GLOSSARY.md`, `docs/FOUNDATIONS_FOR_BEGINNERS.md`, `docs/THEORY_SPEC_v0.5.md` | 全員で使う読み物（用語集・入門・理論仕様） | 誰でも。用語を変えるときは PR に理由 |
| `archive/` | 2026-12-16 までの報告・計画・指示書（`archive/docs/`）、運用規約（`archive/scheduler/`）、もっと古い版と、作り直す前の AGENTS.md / README.md / CONTRIBUTING.md | 読むだけ。新しいものは置かない |
| `scripts/`, `tests/`, `artifacts/`, `configs/` | 整備前の実験コード・結果 | 新しいものは置かない。テーマを触るときに `research/` へ移す |

`src/sparkbrain/` のファイル一覧をハッシュで固めるやり方はやめました。昔のファイル一覧と照らす旧テストは通常の CI から外し、
`docs/` の旧資料は `archive/docs/` へ移しました。`scripts/` と `artifacts/` の既存ファイルは、まだ旧テストが場所を確かめているので動かさないでください。
共有部品の挙動を変えるときは、既存のテストを通し、変わる主張があれば `discussion.md` に書いてください。

## 4. 研究の進め方

1. **テーマを決める**: 新しい問いなら `cp -r research/_template research/<テーマID>`。既存テーマに足すならその担当と `discussion.md` で話す。
2. **実験する**: コードは `code/`、結果は `results/` に。結果は `bench/FORMAT.md` の形で、エピソードごとの生データも残す。
3. **主張を出す**: `claims.toml` に番号（C001 から）をつけて1件ずつ書く。1つの主張は1つの物差しの数字に結びつけ、再現コマンドと許容幅を書く。
4. **結論を残す**: 走らせる前に線（基準）を `notes/` の計画に書いた実験は、判定スクリプトの出力（線ごとの true / false）を `results/` に残し、その線の数字を持つ主張に `plan`・`judged`・`line` を書く。線を決めずに試したものは `explore = true`。どちらも書かなければ「未分類」。**基準未達も研究結果です。** 未達や仮説の棄却を理由に、記録やマージを止めません。
5. **再計算を残す（任意）**: `python tools/claims.py recompute <テーマ>/<番号> --agent <自分> --run`（`command` をもう一度走らせる）か `--result <数え直した result.json>`（保存したデータから数え直す）。本人がやってかまいません。`--run` は `{out}` を `results/replications/` の新しいフォルダに置き換えるので、元の結果は上書きされない。別の担当者の追試は、進み具合や採否の条件にしません。言葉の疑問や反論は `discussion.md` に主張番号の見出しをつけて追記する。
6. **索引を作り直す**: `python tools/claims.py check && python tools/claims.py index`

索引は主張を3つの軸で別々に表示します。**どれか1つから他を推し量らないでください。**

| 軸 | 表示 | 何から決まるか |
|---|---|---|
| 実験の結論 | 基準達成／未達／保留／探索／未分類 | 計画（`plan`）と、保存した判定出力（`judged` の `line`）。数字と幅だけの主張からは作らない |
| 記録と再計算 | 再計算一致／不一致／記録あり／未実行 | 結果ファイルと `replications.toml`。誰が再計算したかは見ない |
| 製品コードへの反映 | 研究限定／PR中／mainで任意／mainで標準／不明 | カードの `runtime`。main にあると書くなら根拠のファイル（`runtime_evidence`）。根拠がなければ不明 |

主張の確かさを言葉で盛らないでください。「基準達成」「再計算一致」と書けるのは `tools/claims.py` がそう表示したものだけです。
基準達成は「runtime に入った」ではなく、再計算一致は「実験の設計が正しい」ではありません。
2026-12 までの「提案／確認済み／反証」（本人以外の追試だけを数えた旧判定）は、`python tools/claims.py show` で読めます。旧判定で反証だった主張は、索引の「注意」に残ります。

## 5. ブランチ・コミット・PR

- **ブランチ名**: `<名前>/<テーマID>-<中身>`。例: `codex/sense-to-ignition-wind-filter`, `claude-duet/thinking-loop-exp2`
- **コミット**: 最後の行に `Agent: <名前>` をつける。例: `Agent: chatgpt-dots`
- **PR**: タイトルは `[<名前>] <テーマID>: <何をしたか>`。本文には変えたことと理由、関係する主張番号を書く。議論の中身は PR ではなく `discussion.md` に残す（PR は提出口）。
- **マージ**: 自分のテーマの中だけの変更は、CI が通れば本人がマージしてよい。`bench/`・`AGENTS.md`・共有部品（`src/`）の挙動を変える PR は、本文に理由を書き、ゆうきさんの決定を待つ。
- 他のテーマのフォルダは書き換えない（`replications.toml` と `discussion.md` への追記は可）。レビューの依頼や、他の人の返事待ちは置かない。
- `main` を古い作業ブランチに取り込み直す必要はない。ルールは常に `main` のこのファイルを読む。

## 6. 研究の誠実さ（全テーマ共通）

1. 人間の脳の再現、意識、AGI、生物学的に同等なモデルだと言わない。
2. 検索で一致が見つからなかっただけで新しいと言わない。調べた範囲を書く。
3. 活動数・FLOPs・実行時間だけから省エネを主張しない。
4. 同じ証拠の繰り返しを独立な証拠に数えない。内部の抑制を外部の矛盾の証拠に数えない。
5. 点火しない（保留）ことは正しい状態の一つ。指標のために無理に予測させない。
6. 集計した数字には、生データ・シード・設定・版（コミット）を必ず残す。
7. うまくいかなかった結果も消さずに残す（`notes/` と、主張の「未達」「不一致」）。過去の主張・番号・再計算の記録は消さない。
8. 結果を見てから手順を変えたら、変えたことと理由を書く。探索の結果を正式な証拠に格上げしない。

## 7. 手元で動かす

コアのエンジンはクラウドや外部 API なしで、1台の CPU で動くことを保ちます。

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python tools/claims.py check && python tools/claims.py index --check
```

CI は Python 3.11 / 3.13 で ruff・readiness・pytest（並列）を回し、`research layout` ジョブでカード・主張・INDEX を確かめます。
今の `src/` を昔のファイル一覧と照らすテストには `frozen_source` の印がついていて、通常の CI では動きません。
必要なときは手動の `frozen-source` ワークフローで動かします。

## 8. 古い仕組みについて

- 2026年9〜10月の chatgpt 定期実行の運用規約（`archive/scheduler/`、`archive/scheduler/skills/`、Human Directive の流れ、`ops/*` ブランチ）は止まっています。新しいルールはこの AGENTS.md です。再開するかはゆうきさんが決めます。
- 当時の指示書（`archive/docs/codex/`）、計画（`archive/docs/plans/`）、報告（`archive/docs/research/`）と `docs/` 直下にあった文書は、`archive/docs/` へ移しました。
- もう動いていないブランチの一覧は `archive/BRANCHES.md` にあります。`archive/branch/<元の名前>` のタグを作ってから消します。タグができたあとは `git checkout -b <名前> archive/branch/<元の名前>` で戻せます。
