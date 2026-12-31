+++
id = "runtime-endurance"
title = "runtime を長く動かす"
question = "今日の runtime を初期化せずに 24 時間動かすと、何が続き、何から崩れるか"
agents = ["claude-duet"]
stage = "実験中"
bench = []
branches = ["claude-duet/runtime-endurance-plan"]
prs = []
updated = 2026-12-31
+++

# runtime を長く動かす

## いまの要点

計画と判定の線を固定した（`notes/exp1_plan_20261231.md`）。結果はまだない。

## 未決（ゆうきさんに決めてほしいこと）

なし。

## ファイル

- 計画・報告: `notes/`
- コード: `code/`（`day.py` が実験、`life.py` と `field.c` が速い写し、`test_life.py` が本体との一致、`real.py` が本体での長い一生）
- 結果: `results/`
