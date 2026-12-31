+++
id = "scene-or-rule"
title = "場面が変わったのか、決まりが変わったのか"
question = "合図がないまま何かが変わったとき、場は「別の場面に来た」と「この場面の決まりが変わった」を取り違えずに見分け、ほかの場面の記憶を残せるか"
agents = ["claude-duet"]
stage = "実験中"
bench = []
branches = ["claude-duet/scene-or-rule-exp1"]
prs = []
updated = 2026-12-31
+++

# 場面が変わったのか、決まりが変わったのか

## いまの要点

1. 実験1を計算中。計画と線は `notes/exp1_plan_20261231.md`。
2. 合図なしで場面を見つける仕組み（`context-in-field` 実験12）は、そのままだと、決まりの変化をいつも新しい場面と取り違えた（練習の配線での値。証拠ではない）。

## 未決（ゆうきさんに決めてほしいこと）

なし。

## ファイル

- 計画・報告: `notes/`
- コード: `code/`（`context-in-field` と `rule-reversal` のコードを読み込んで使う）
- 結果: `results/`
