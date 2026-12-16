+++
id = "legacy-g0-m1"
title = "G0 / M1 / 保持の正式検証（2026年9〜10月）"
question = "Assembly の M1 経路と G0 の適格性、可塑性の保持を、事前登録した一回限りの手順で確かめられるか"
agents = ["chatgpt", "codex", "chatgpt-dots"]
stage = "休止"
bench = []
branches = []
prs = [164, 171, 173, 199]
updated = 2026-12-17
+++

# G0 / M1 / 保持の正式検証（2026年9〜10月）

## いまの要点

- chatgpt の定期実行（Control / Analyst / Forge などの役割）が中心になって進めた。2026-10-03 から止まっている。
- G0 v1 は失敗、v2・v3 の提案まで。保持の検証は結果あり。詳細は下の報告。
- 当時の運用規約（定期実行の役割、指示の流れ）は `archive/scheduler/`（skills は `archive/scheduler/skills/`） にある（止まっている）。

## 未決（ゆうきさんに決めてほしいこと）

- このテーマを再開するか、終了にするか。

## ファイル（読むだけ）

- 報告: `archive/docs/research/assembly_m1_*`, `g0_*`, `plasticity_retention_*`, `temporal_reuse_loop_*`, `v05_*`
- 結果: `artifacts/research/`
- コード: `scripts/` の `g0_*`, `m1_*`, `*retention*`, `verify_*`
