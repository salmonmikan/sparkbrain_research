+++
id = "legacy-g0-m1"
title = "G0 / M1 / 保持の正式検証（2026年9〜10月）"
question = "Assembly の M1 経路と G0 の適格性、可塑性の保持を、事前登録した一回限りの手順で確かめられるか"
agents = ["chatgpt", "codex", "chatgpt-dots"]
stage = "終了"
bench = []
branches = []
prs = [164, 171, 173, 199]
updated = 2027-01-01
+++

# G0 / M1 / 保持の正式検証（2026年9〜10月）

## いまの要点

- **2027-01-01 に終了。** ゆうきさんが「終わりにする」と決めた。記録・結果・コード・古いブランチは消さずに残す。
- chatgpt の定期実行（Control / Analyst / Forge などの役割）が中心になって進めた。2026-10-03 から止まっていた。
- 当時の運用規約（定期実行の役割、指示の流れ）は `archive/scheduler/`（skills は `archive/scheduler/skills/`） にある（止まっている）。

## どこまで進んだか

- **保持の検証（v5）**: 1回動かして結果あり。事前に決めた合格の線に、2つの条件とも届かなかった（`plasticity_retention_results_20261002.md`）。
- **G0（M1 と学習済み v0.5 を安全に複製・隔離できるかの入口確認）**: v1 は1回きりの試行が途中終了（exit 137、原因不明）。v2・v3 は提案まで。実行も承認もされていない。
- **M1 経路の試験（M1 が Assembly 由来の特徴を使うか）**: 手順書まで。一度も動かしていない。
- 関係する PR（#164, #171, #173, #199）は 2026-12-17 にマージなしで閉じた。

## 終了の理由

- 当時の本当の問いは、後の研究がもう答えを出している。
  - Assembly 由来の証拠は判断の役に立つか: 生の表現と同じか下（0.534 対 0.542、#207。履歴が要る課題でも同じ成績、#210。`research/assembly-evidence/`、`research/sense-to-ignition/`）。
  - 学んだつながりは記憶の保持に効くか: `research/v05-assembly-revision/` と、2026-12 からの動き続ける場の研究（`research/INDEX.md`）が今のやり方で調べている。
- 答えがないまま残るのは、G0 そのものと、M1 本体での経路試験だけ。今の研究は M1 も G0 も使っていない。
- 当時の手順は「ファイル一覧をハッシュで固めて一回だけ動かす」やり方で、今は使っていない。当時の確認用テスト（`python -m pytest -m frozen_source`）のうち G0・M1 まわりの5ファイルを 2027-01-01 の main で動かすと、ほとんどがエラーになった（原因を確かめたのは1ファイルで、旧資料を `archive/docs/` へ移したためのファイル不在）。再開するなら凍結と実行環境の作り直しからになる。

## 未決（ゆうきさんに決めてほしいこと）

なし

## ファイル（読むだけ）

- 報告: `archive/docs/research/assembly_m1_*`, `g0_*`, `plasticity_retention_*`, `temporal_reuse_loop_*`, `v05_*`
- 結果: `artifacts/research/`
- コード: `scripts/` の `g0_*`, `m1_*`, `*retention*`, `verify_*`
